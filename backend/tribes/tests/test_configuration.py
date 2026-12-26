"""Superuser configuration (tribes.configure), locks, the configuration log
and the chief tools (About edit, stepping down)."""

import json
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import (
    Client,
    RequestFactory,
    TestCase,
    override_settings,
)

from audit.models import AuditEntry
from groups.features.registry import FEATURE_DEFINITIONS
from groups.models import AffiliationType, PilotFeature
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationPreference,
)
from tribes.admin import TribeAdmin, TribeGroupAdmin
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeConfigChange,
    TribeGroup,
    TribeGroupChief,
    TribeGroupRank,
    TribeGroupRequirement,
)
from tribes.tests.test_chief_volunteers import (  # noqa: F401  # pylint: disable=unused-import
    EXECUTOR_CHARACTER_ID,
    _auth,
    _pilot,
    _veteran,
    setUpModule,
)

BASE_URL = "/api/tribes"


def _membership_feature_code() -> str:
    return next(
        code
        for code, definition in sorted(FEATURE_DEFINITIONS.items())
        if definition.scope == "tribe_membership"
    )


@override_settings(ALLIANCE_EXECUTOR_CHARACTER_ID=EXECUTOR_CHARACTER_ID)
class ConfigurationTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        for target in ("tribes.tasks.discord",):
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.root = _pilot("root", 91001, "Root Admin", 800)
        self.root.is_superuser = True
        self.root.save()
        # A holder of the staff permission behind tribes.configure.
        self.staff = _pilot("staff", 91002, "Staff Holder", 801)
        self.staff.user_permissions.add(
            Permission.objects.get(
                codename="change_tribegroup", content_type__app_label="tribes"
            )
        )
        self.executor = _pilot(
            "executor", EXECUTOR_CHARACTER_ID, "The Executor", 799
        )
        self.chief = _pilot("chief", 92001, "Group Chief", 701)
        self.other_chief = _pilot("other", 92002, "Other Chief", 702)
        self.member = _pilot("member", 92003, "Plain Member", 703)
        self.tribe = Tribe.objects.create(name="Pulse", slug="pulse-cfg")
        self.other_tribe = Tribe.objects.create(name="Supply", slug="sup-cfg")
        self.group = TribeGroup.objects.create(
            tribe=self.tribe, name="Fishermen", code="pulse.fish-cfg"
        )
        self.other_group = TribeGroup.objects.create(
            tribe=self.other_tribe, name="Miners", code="supply.mine-cfg"
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.chief
        )
        TribeGroupChief.objects.create(
            tribe_group=self.other_group, region="EU", user=self.other_chief
        )
        _veteran(self.member, self.group)

    def _call(self, method, path, user=None, body=None):
        extra = _auth(user) if user else {}
        return getattr(self.client, method)(
            f"{BASE_URL}{path}",
            data=json.dumps(body) if body is not None else None,
            content_type="application/json",
            **extra,
        )

    # ---- who may configure ------------------------------------------

    def test_config_is_for_superusers_and_tribe_staff(self):
        path = f"/groups/{self.group.pk}/config"
        self.assertEqual(self._call("get", path).status_code, 401)
        for user in (self.member, self.chief, self.other_chief):
            self.assertEqual(self._call("get", path, user).status_code, 403)
        for user in (self.root, self.staff):
            response = self._call("get", path, user)
            self.assertEqual(response.status_code, 200)
            self.assertIn("rules", response.json())
        self.assertEqual(
            self._call("get", "/groups/999999/config", self.root).status_code,
            404,
        )

    # ---- rules and switches -----------------------------------------

    def test_superuser_changes_rules_and_it_is_logged(self):
        alliance = AffiliationType.objects.create(
            name="Alliance",
            group=self.chief.groups.model.objects.create(name="Alliance G"),
            priority=40,
        )
        response = self._call(
            "patch",
            f"/groups/{self.group.pk}/rules",
            self.root,
            {
                "required_token_type": "Industry",
                "require_off_trial": True,
                "allowed_affiliation_ids": [alliance.pk],
                "fleets_enabled": False,
                "roster_hidden": True,
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.group.refresh_from_db()
        self.assertEqual(self.group.required_token_type, "Industry")
        self.assertTrue(self.group.require_off_trial)
        self.assertFalse(self.group.fleets_enabled)
        self.assertTrue(self.group.roster_hidden)
        self.assertEqual(
            list(self.group.allowed_affiliations.all()), [alliance]
        )
        change = TribeConfigChange.objects.get(action="rules")
        self.assertEqual(change.user, self.root)
        self.assertEqual(change.tribe_group, self.group)
        self.assertEqual(change.before["fleets_enabled"], True)
        self.assertEqual(change.after["fleets_enabled"], False)
        self.assertTrue(
            AuditEntry.objects.filter(summary__contains="Fishermen").exists()
        )

    def test_superuser_makes_a_group_invite_only_with_posts_off(self):
        response = self._call(
            "patch",
            f"/groups/{self.group.pk}/rules",
            self.root,
            {"invite_only": True, "posts_enabled": False},
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["invite_only"])
        self.assertFalse(response.json()["posts_enabled"])
        change = TribeConfigChange.objects.get(action="rules")
        self.assertEqual(change.before["invite_only"], False)
        self.assertEqual(change.after["invite_only"], True)
        # Publishing as the group is off for its chief too.
        group = self._call(
            "get",
            f"/{self.group.tribe_id}/groups/{self.group.pk}",
            self.chief,
        ).json()
        self.assertTrue(group["can_manage"])
        self.assertFalse(group["can_post"])
        self.assertTrue(group["can_schedule_fleets"])

    def test_chief_cannot_make_the_group_invite_only(self):
        response = self._call(
            "patch",
            f"/groups/{self.group.pk}/rules",
            self.chief,
            {"invite_only": True},
        )
        self.assertEqual(response.status_code, 403)
        self.group.refresh_from_db()
        self.assertFalse(self.group.invite_only)

    def test_rules_refuse_chiefs_members_anonymous_and_bad_input(self):
        path = f"/groups/{self.group.pk}/rules"
        body = {"require_off_trial": True}
        self.assertEqual(
            self._call("patch", path, None, body).status_code, 401
        )
        for user in (self.chief, self.other_chief, self.member):
            self.assertEqual(
                self._call("patch", path, user, body).status_code, 403
            )
        self.group.refresh_from_db()
        self.assertFalse(self.group.require_off_trial)
        bad_token = self._call(
            "patch", path, self.root, {"required_token_type": "Public"}
        )
        self.assertEqual(bad_token.status_code, 400)
        bad_affiliation = self._call(
            "patch", path, self.root, {"allowed_affiliation_ids": [987654]}
        )
        self.assertEqual(bad_affiliation.status_code, 400)
        self.assertEqual(TribeConfigChange.objects.count(), 0)

    def test_token_type_can_be_cleared(self):
        self.group.required_token_type = "Industry"
        self.group.save()
        response = self._call(
            "patch",
            f"/groups/{self.group.pk}/rules",
            self.root,
            {"required_token_type": ""},
        )
        self.assertEqual(response.status_code, 200)
        self.group.refresh_from_db()
        self.assertEqual(self.group.required_token_type, "")

    def test_chief_cannot_flip_switches_in_publishing_settings(self):
        path = f"/groups/{self.group.pk}/publishing"
        flipped = self._call(
            "patch", path, self.chief, {"fleets_enabled": False}
        )
        self.assertEqual(flipped.status_code, 403)
        self.group.refresh_from_db()
        self.assertTrue(self.group.fleets_enabled)
        # The form sends the current value back: that is not a change.
        same = self._call("patch", path, self.chief, {"fleets_enabled": True})
        self.assertEqual(same.status_code, 200, same.content)
        # Other publishing settings stay with the chief.
        policy = self._call(
            "patch", path, self.chief, {"post_policy": "members"}
        )
        self.assertEqual(policy.status_code, 200)
        by_superuser = self._call(
            "patch", path, self.root, {"fleets_enabled": False}
        )
        self.assertEqual(by_superuser.status_code, 200)
        self.group.refresh_from_db()
        self.assertFalse(self.group.fleets_enabled)
        self.assertTrue(
            TribeConfigChange.objects.filter(action="switches").exists()
        )

    # ---- grants -----------------------------------------------------

    def test_grant_and_revoke_a_feature(self):
        code = _membership_feature_code()
        feature = PilotFeature.objects.create(
            code=code, label="x", scope="tribe_membership"
        )
        path = f"/groups/{self.group.pk}/grants"
        response = self._call(
            "put", path, self.root, {"code": code, "granted": True}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(feature.tribe_groups.filter(pk=self.group.pk).exists())
        row = next(r for r in response.json() if r["code"] == code)
        self.assertTrue(row["granted"])
        response = self._call(
            "put", path, self.root, {"code": code, "granted": False}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            feature.tribe_groups.filter(pk=self.group.pk).exists()
        )
        self.assertEqual(
            TribeConfigChange.objects.filter(action="grant").count(), 2
        )

    def test_staff_with_the_permission_cannot_grant_but_sees_grants(self):
        code = _membership_feature_code()
        PilotFeature.objects.create(
            code=code, label="x", scope="tribe_membership"
        )
        response = self._call(
            "put",
            f"/groups/{self.group.pk}/grants",
            self.staff,
            {"code": code, "granted": True},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"],
            "Only superusers can grant or revoke pilot features.",
        )
        self.assertFalse(
            PilotFeature.objects.get(code=code).tribe_groups.exists()
        )
        staff_config = self._call(
            "get", f"/groups/{self.group.pk}/config", self.staff
        ).json()
        self.assertFalse(staff_config["can_grant"])
        root_config = self._call(
            "get", f"/groups/{self.group.pk}/config", self.root
        ).json()
        self.assertTrue(root_config["can_grant"])

    def test_grant_refuses_others_and_bad_codes(self):
        code = _membership_feature_code()
        PilotFeature.objects.create(
            code=code, label="x", scope="tribe_membership"
        )
        path = f"/groups/{self.group.pk}/grants"
        body = {"code": code, "granted": True}
        self.assertEqual(self._call("put", path, None, body).status_code, 401)
        for user in (self.chief, self.other_chief, self.member):
            self.assertEqual(
                self._call("put", path, user, body).status_code, 403
            )
        # A staff-scoped feature can't be handed to a group.
        for bad in ("tribes.configure", "no.such.feature"):
            response = self._call(
                "put", path, self.root, {"code": bad, "granted": True}
            )
            self.assertEqual(response.status_code, 400)
        self.assertFalse(
            PilotFeature.objects.get(code=code).tribe_groups.exists()
        )

    def test_grant_needs_a_synced_feature(self):
        response = self._call(
            "put",
            f"/groups/{self.group.pk}/grants",
            self.root,
            {"code": _membership_feature_code(), "granted": True},
        )
        self.assertEqual(response.status_code, 409)

    # ---- locks ------------------------------------------------------

    def _requirement(self):
        return TribeGroupRequirement.objects.create(tribe_group=self.group)

    def test_superuser_locks_and_chief_cannot_change_a_locked_item(self):
        requirement = self._requirement()
        rank = TribeGroupRank.objects.create(
            tribe_group=self.group, name="Strategic", code="strategic"
        )
        for item, kind in ((requirement, "requirements"), (rank, "ranks")):
            lock = f"/groups/{self.group.pk}/{kind}/{item.pk}/lock"
            self.assertEqual(
                self._call(
                    "put", lock, self.chief, {"locked": True}
                ).status_code,
                403,
            )
            self.assertEqual(
                self._call("put", lock, None, {"locked": True}).status_code,
                401,
            )
            ok = self._call("put", lock, self.root, {"locked": True})
            self.assertEqual(ok.status_code, 200)
            item.refresh_from_db()
            self.assertTrue(item.locked)
        self.assertEqual(
            TribeConfigChange.objects.filter(
                action__in=("requirement_lock", "rank_lock")
            ).count(),
            2,
        )

        removed = self._call(
            "delete",
            f"/groups/{self.group.pk}/requirements/{requirement.pk}",
            self.chief,
        )
        self.assertEqual(removed.status_code, 403)
        self.assertTrue(
            TribeGroupRequirement.objects.filter(pk=requirement.pk).exists()
        )
        renamed = self._call(
            "patch",
            f"/groups/{self.group.pk}/ranks/{rank.pk}",
            self.chief,
            {"name": "Mine now"},
        )
        self.assertEqual(renamed.status_code, 403)
        rank.refresh_from_db()
        self.assertEqual(rank.name, "Strategic")
        dropped = self._call(
            "delete", f"/groups/{self.group.pk}/ranks/{rank.pk}", self.chief
        )
        self.assertEqual(dropped.status_code, 403)

        # A superuser still can, and unlocking gives it back to the chief.
        by_root = self._call(
            "patch",
            f"/groups/{self.group.pk}/ranks/{rank.pk}",
            self.root,
            {"name": "Root's"},
        )
        self.assertEqual(by_root.status_code, 200, by_root.content)
        self._call(
            "put",
            f"/groups/{self.group.pk}/ranks/{rank.pk}/lock",
            self.staff,
            {"locked": False},
        )
        again = self._call(
            "patch",
            f"/groups/{self.group.pk}/ranks/{rank.pk}",
            self.chief,
            {"name": "Chief's"},
        )
        self.assertEqual(again.status_code, 200)

    def test_chief_edits_unlocked_and_cannot_lock_across_groups(self):
        rank = TribeGroupRank.objects.create(
            tribe_group=self.group, name="Skirmish", code="skirmish"
        )
        response = self._call(
            "patch",
            f"/groups/{self.group.pk}/ranks/{rank.pk}",
            self.chief,
            {"name": "Skirmish FC"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["ranks"][0]["locked"])
        # Another tribe's chief can't touch this group's ranks at all.
        denied = self._call(
            "patch",
            f"/groups/{self.group.pk}/ranks/{rank.pk}",
            self.other_chief,
            {"name": "Mine"},
        )
        self.assertEqual(denied.status_code, 403)
        # The lock URL must name the rank's own group.
        wrong = self._call(
            "put",
            f"/groups/{self.other_group.pk}/ranks/{rank.pk}/lock",
            self.root,
            {"locked": True},
        )
        self.assertEqual(wrong.status_code, 404)

    # ---- the log ----------------------------------------------------

    def test_log_is_for_superusers_and_filters(self):
        self._call(
            "patch",
            f"/groups/{self.group.pk}/rules",
            self.root,
            {"require_off_trial": True},
        )
        self._call(
            "patch",
            f"/groups/{self.other_group.pk}/rules",
            self.root,
            {"require_off_trial": True},
        )
        self.assertEqual(self._call("get", "/config-log").status_code, 401)
        for user in (self.chief, self.member):
            self.assertEqual(
                self._call("get", "/config-log", user).status_code, 403
            )
        everything = self._call("get", "/config-log", self.staff).json()
        self.assertEqual(everything["total"], 2)
        mine = self._call(
            "get", f"/config-log?group_id={self.group.pk}", self.root
        ).json()
        self.assertEqual(mine["total"], 1)
        row = mine["changes"][0]
        self.assertEqual(row["user_name"], "root")
        self.assertEqual(row["after"], {"require_off_trial": True})
        capped = self._call("get", "/config-log?limit=100000", self.root)
        self.assertEqual(capped.status_code, 200)

    def test_requirement_and_rank_edits_by_chiefs_are_logged(self):
        self._call(
            "post",
            f"/groups/{self.group.pk}/ranks",
            self.chief,
            {"name": "Warzone"},
        )
        change = TribeConfigChange.objects.get(action="rank")
        self.assertEqual(change.user, self.chief)
        self.assertEqual(change.tribe_group, self.group)

    # ---- tribe settings ---------------------------------------------

    def test_staff_who_configure_tribes_cannot_choose_a_channel(self):
        path = f"/{self.tribe.pk}/settings"
        refused = self._call(
            "patch", path, self.staff, {"discord_channel_id": 123456}
        )
        self.assertEqual(refused.status_code, 403, refused.content)
        self.tribe.refresh_from_db()
        self.assertIsNone(self.tribe.discord_channel_id)
        saved = self._call(
            "patch",
            path,
            self.staff,
            {"description": "New words", "discord_channel_id": None},
        )
        self.assertEqual(saved.status_code, 200, saved.content)

    def test_staff_cannot_choose_a_channel_in_the_django_admin(self):
        for model_admin in (
            TribeAdmin(Tribe, admin.site),
            TribeGroupAdmin(TribeGroup, admin.site),
        ):
            pages = [model_admin, *model_admin.get_inline_instances(None)]
            for page in pages:
                if getattr(page, "model", None) not in (Tribe, TribeGroup):
                    continue
                for user, locked in ((self.staff, True), (self.root, False)):
                    request = RequestFactory().get("/")
                    request.user = user
                    with self.subTest(page=page, user=user.username):
                        self.assertEqual(
                            "discord_channel_id"
                            in page.get_readonly_fields(request),
                            locked,
                        )

    def test_tribe_settings(self):
        path = f"/{self.tribe.pk}/settings"
        body = {"description": "Fresh words", "discord_channel_id": 123456}
        self.assertEqual(
            self._call("patch", path, None, body).status_code, 401
        )
        for user in (self.chief, self.other_chief, self.member):
            self.assertEqual(
                self._call("patch", path, user, body).status_code, 403
            )
        response = self._call("patch", path, self.root, body)
        self.assertEqual(response.status_code, 200, response.content)
        self.tribe.refresh_from_db()
        self.assertEqual(self.tribe.description, "Fresh words")
        self.assertEqual(self.tribe.discord_channel_id, 123456)
        self.assertTrue(
            TribeConfigChange.objects.filter(action="tribe").exists()
        )
        unknown = self._call(
            "patch", path, self.root, {"discord_guild_id": 42}
        )
        self.assertEqual(unknown.status_code, 400)
        cleared = self._call(
            "patch", path, self.root, {"discord_channel_id": None}
        )
        self.assertEqual(cleared.status_code, 200)
        self.tribe.refresh_from_db()
        self.assertIsNone(self.tribe.discord_channel_id)
        too_long = self._call(
            "patch", path, self.root, {"description": "x" * 5000}
        )
        self.assertEqual(too_long.status_code, 422)
        self.assertEqual(
            self._call(
                "patch", "/999999/settings", self.root, body
            ).status_code,
            404,
        )

    # ---- About ------------------------------------------------------

    def test_chief_edits_about_and_others_cannot(self):
        path = f"/groups/{self.group.pk}/about"
        body = {"description": "Short", "content": "# Hello\n\nLong text"}
        self.assertEqual(
            self._call("patch", path, None, body).status_code, 401
        )
        for user in (self.other_chief, self.member):
            self.assertEqual(
                self._call("patch", path, user, body).status_code, 403
            )
        response = self._call("patch", path, self.chief, body)
        self.assertEqual(response.status_code, 200, response.content)
        self.group.refresh_from_db()
        self.assertEqual(self.group.description, "Short")
        self.assertEqual(self.group.content, "# Hello\n\nLong text")
        change = TribeConfigChange.objects.get(action="about")
        self.assertEqual(change.user, self.chief)
        self.assertEqual(
            self._call("patch", path, self.root, {"content": "R"}).status_code,
            200,
        )
        too_long = self._call(
            "patch", path, self.chief, {"content": "x" * 20001}
        )
        self.assertEqual(too_long.status_code, 422)
        self.assertEqual(
            self._call(
                "patch", "/groups/999999/about", self.root, body
            ).status_code,
            404,
        )

    def test_about_is_stored_as_text_not_html(self):
        script = "<script>alert(1)</script>"
        self._call(
            "patch",
            f"/groups/{self.group.pk}/about",
            self.chief,
            {"content": script},
        )
        self.group.refresh_from_db()
        # Stored as written; the page escapes it when rendering markdown.
        self.assertEqual(self.group.content, script)

    # ---- stepping down ----------------------------------------------

    def test_chief_steps_down_and_names_a_successor(self):
        path = f"/{self.tribe.pk}/groups/{self.group.pk}/chief/step-down"
        with patch(
            "notifications.service._web_push_configured", return_value=True
        ), patch("notifications.service._enqueue_delivery"):
            with self.captureOnCommitCallbacks(execute=True):
                response = self._call(
                    "post",
                    path,
                    self.chief,
                    {"successor_user_id": self.member.pk},
                )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["nominated_user_id"], self.member.pk)
        # The executor hears on the website; no Discord DM unless opted in.
        sent = NotificationDelivery.objects.filter(
            notification_type="tribes.chief_stepped_down"
        )
        self.assertEqual(
            set(sent.values_list("channel", flat=True)),
            {NotificationChannel.WEB},
        )
        self.assertEqual(sent.first().user.pk, self.executor.pk)
        self.assertFalse(
            TribeGroupChief.objects.filter(tribe_group=self.group).exists()
        )
        offer = TribeChiefVolunteer.objects.get(user=self.member)
        self.assertEqual(offer.status, TribeChiefVolunteer.STATUS_PENDING)
        self.assertEqual(offer.nominated_by, self.chief)
        # Nothing seated: the successor is not a chief until appointed.
        self.assertFalse(
            TribeGroupChief.objects.filter(user=self.member).exists()
        )
        self.assertTrue(
            TribeConfigChange.objects.filter(action="step_down").exists()
        )

    def test_step_down_dm_only_when_the_executor_opted_in(self):
        NotificationPreference.objects.create(
            user=self.executor,
            notification_type="tribes.chief_stepped_down",
            channel=NotificationChannel.DISCORD,
            enabled=True,
        )
        with patch(
            "notifications.service._web_push_configured", return_value=True
        ), patch("notifications.service._enqueue_delivery"):
            with self.captureOnCommitCallbacks(execute=True):
                self._call(
                    "post",
                    f"/{self.tribe.pk}/groups/{self.group.pk}/chief/step-down",
                    self.chief,
                    {"successor_user_id": self.member.pk},
                )
        channels = set(
            NotificationDelivery.objects.filter(
                notification_type="tribes.chief_stepped_down"
            ).values_list("channel", flat=True)
        )
        self.assertEqual(
            channels, {NotificationChannel.WEB, NotificationChannel.DISCORD}
        )

    def test_step_down_without_a_successor(self):
        response = self._call(
            "post",
            f"/{self.tribe.pk}/groups/{self.group.pk}/chief/step-down",
            self.chief,
            {},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["nominated_user_id"])
        self.assertFalse(TribeChiefVolunteer.objects.exists())

    def test_step_down_refusals(self):
        path = f"/{self.tribe.pk}/groups/{self.group.pk}/chief/step-down"
        self.assertEqual(self._call("post", path, None, {}).status_code, 401)
        # Not a chief of this group: members and other tribes' chiefs.
        for user in (self.member, self.other_chief, self.root):
            self.assertEqual(
                self._call("post", path, user, {}).status_code, 403
            )
        self.assertTrue(
            TribeGroupChief.objects.filter(tribe_group=self.group).exists()
        )
        # A successor must be an active member of the group.
        outsider = self._call(
            "post",
            path,
            self.chief,
            {"successor_user_id": self.other_chief.pk},
        )
        self.assertEqual(outsider.status_code, 400)
        self.assertEqual(
            self._call(
                "post", path, self.chief, {"successor_user_id": self.chief.pk}
            ).status_code,
            400,
        )
        self.assertEqual(
            self._call(
                "post", path, self.chief, {"successor_user_id": 987654}
            ).status_code,
            404,
        )
        # A failed nomination leaves the seat as it was.
        self.assertTrue(
            TribeGroupChief.objects.filter(tribe_group=self.group).exists()
        )
        self.assertFalse(TribeChiefVolunteer.objects.exists())

    def test_tribe_chief_steps_down(self):
        self.tribe.chief = self.chief
        self.tribe.save()
        path = f"/{self.tribe.pk}/chief/step-down"
        self.assertEqual(
            self._call("post", path, self.other_chief, {}).status_code, 403
        )
        response = self._call(
            "post", path, self.chief, {"successor_user_id": self.member.pk}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.tribe.refresh_from_db()
        self.assertIsNone(self.tribe.chief)
        offer = TribeChiefVolunteer.objects.get(user=self.member)
        self.assertIsNone(offer.tribe_group)
        self.assertEqual(offer.nominated_by, self.chief)


@override_settings(ALLIANCE_EXECUTOR_CHARACTER_ID=EXECUTOR_CHARACTER_ID)
class CandidateSearchTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.chief = _pilot("chief2", 93001, "Seat Holder", 711)
        self.member = _pilot("member2", 93002, "Searchable Member", 712)
        self.outsider = _pilot("outsider2", 93003, "Searchable Outsider", 713)
        tribe = Tribe.objects.create(name="Pulse", slug="pulse-cand")
        self.group = TribeGroup.objects.create(
            tribe=tribe, name="Fishermen", code="pulse.fish-cand"
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.chief
        )
        _veteran(self.member, self.group)

    def test_seated_chief_searches_only_their_members(self):
        url = (
            f"{BASE_URL}/chief-candidates?q=Searchable"
            f"&tribe_group_id={self.group.pk}"
        )
        response = self.client.get(url, **_auth(self.chief))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["user_id"] for row in response.json()], [self.member.pk]
        )
        # Someone who doesn't hold a seat still can't.
        self.assertEqual(
            self.client.get(url, **_auth(self.member)).status_code, 403
        )

    def test_tribe_chief_searches_the_tribes_members(self):
        tribe = self.group.tribe
        tribe.chief = self.outsider
        tribe.save()
        url = f"{BASE_URL}/chief-candidates?q=Searchable&tribe_id={tribe.pk}"
        response = self.client.get(url, **_auth(self.outsider))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["user_id"] for row in response.json()], [self.member.pk]
        )
        # A group seat holder or a plain member isn't the tribe's chief.
        for user in (self.chief, self.member):
            self.assertEqual(
                self.client.get(url, **_auth(user)).status_code, 403
            )
        self.assertEqual(self.client.get(url).status_code, 401)

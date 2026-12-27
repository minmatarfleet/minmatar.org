"""Chief membership review: decline reasons and waits, the pilot's DMs,
the queue, the review pane and the audit log."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.contrib.contenttypes.models import ContentType
from django.db.models import signals as django_signals
from django.db import connection
from django.db.models import QuerySet
from django.test.utils import CaptureQueriesContext
from django.test import Client, TestCase
from django.utils import timezone

from alliance.helpers.trial_peers import build_peers, compare_in_corp
from discord.exceptions import DiscordRoleAssignmentError
from discord.models import DiscordUser
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCorporation,
    EveLocation,
    EvePlayer,
)
from eveonline.models.characters import EveCharacterSkill
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember
from groups.models import UserCommunityStatus, UserCommunityStatusHistory
from notifications.channels import _discord_components
from notifications.models import NotificationDelivery
from notifications.types.tribes import (
    render_membership_approved,
    render_membership_declined,
)
from tribes.helpers.membership_decisions import short_date
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
    TribeGroupMembershipCharacter,
    TribeGroupMembershipHistory,
    TribeGroupRequirement,
    TribeGroupRequirementAssetType,
    TribeGroupRequirementSkill,
)
from tribes.tests.test_helpers import make_eve_type
from app.testing import make_token

BASE_URL = "/api/tribes"
NAGLFAR = 19722
CAPITAL_SHIPS = 23950


def setUpModule():
    # pylint: disable-next=import-outside-toplevel
    from discord.signals import user_group_changed  # noqa: PLC0415

    django_signals.m2m_changed.disconnect(
        user_group_changed,
        sender=User.groups.through,
        dispatch_uid="user_group_changed",
    )


class ReviewFixture(TestCase):
    """A Dreads group with a chief, a Naglfar-on-staging requirement plus
    Capital Ships IV, and one pending applicant with two characters."""

    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Capitals", slug="capitals")
        self.group = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Dreads",
            welcome_note="Form-ups are posted in #dreads.",
        )
        self.chief = User.objects.create_user(username="chief")
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.chief
        )
        self.chief_main = EveCharacter.objects.create(
            character_id=3001, character_name="Chief Main", user=self.chief
        )
        EvePlayer.objects.update_or_create(
            user=self.chief,
            defaults={
                "primary_character": self.chief_main,
                "nickname": "chief",
            },
        )

        self.staging = EveLocation.objects.create(
            location_id=60001,
            location_name="Amamake - Freeport",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            short_name="Amamake",
            staging_active=True,
        )
        requirement = TribeGroupRequirement.objects.create(
            tribe_group=self.group
        )
        asset_type = TribeGroupRequirementAssetType.objects.create(
            requirement=requirement,
            eve_type=make_eve_type(NAGLFAR, "Naglfar"),
        )
        asset_type.locations.add(self.staging)
        TribeGroupRequirementSkill.objects.create(
            requirement=requirement,
            eve_type=make_eve_type(CAPITAL_SHIPS, "Capital Ships"),
            minimum_level=4,
        )

        EveCorporation.objects.create(
            corporation_id=98000001, name="Soltech Armada", ticker="SLTAR"
        )
        self.pilot = User.objects.create_user(username="pilot")
        self.pilot.user_permissions.add(
            Permission.objects.get(
                codename="add_tribegroupmembership",
                content_type=ContentType.objects.get(
                    app_label="tribes", model="tribegroupmembership"
                ),
            )
        )
        DiscordUser.objects.create(id=888, discord_tag="p#1", user=self.pilot)
        self.main = EveCharacter.objects.create(
            character_id=1001,
            character_name="Lazarus Li",
            user=self.pilot,
            corporation_id=98000001,
        )
        self.hauler = EveCharacter.objects.create(
            character_id=1002,
            character_name="Laz Hauling",
            user=self.pilot,
            corporation_id=98000001,
        )
        EveCharacter.objects.create(
            character_id=1003,
            character_name="Laz Scout",
            user=self.pilot,
            corporation_id=98000001,
        )
        EvePlayer.objects.update_or_create(
            user=self.pilot,
            defaults={"primary_character": self.main, "nickname": "pilot"},
        )

        # The hauler's Naglfar sits on staging and counts; the main's is in
        # Jita and doesn't.
        EveCharacterAsset.objects.create(
            character=self.hauler,
            type_id=NAGLFAR,
            type_name="Naglfar",
            location_id=60001,
            location_name="Amamake - Freeport",
        )
        EveCharacterAsset.objects.create(
            character=self.main,
            type_id=NAGLFAR,
            type_name="Naglfar",
            location_id=60003760,
            location_name="Jita IV - Moon 4",
        )
        for character, level in ((self.hauler, 5), (self.main, 3)):
            EveCharacterSkill.objects.create(
                character=character,
                skill_id=CAPITAL_SHIPS,
                skill_name="Capital Ships",
                skill_level=level,
                skill_points=1000,
            )

        self.membership = TribeGroupMembership.objects.create(
            user=self.pilot,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_PENDING,
        )
        for character in (self.main, self.hauler):
            TribeGroupMembershipCharacter.objects.create(
                membership=self.membership, character=character
            )

    def url(self, suffix: str) -> str:
        return f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/{suffix}"

    def as_chief(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.chief)}"}

    def as_pilot(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.pilot)}"}

    def deny(self, **body):
        return self.client.post(
            self.url(f"memberships/{self.membership.pk}/deny"),
            data=body,
            content_type="application/json",
            **self.as_chief(),
        )

    def apply(self):
        return self.client.post(
            self.url("memberships"),
            data={"character_ids": [1001]},
            content_type="application/json",
            **self.as_pilot(),
        )


@patch("notifications.service.deliver_notification")
class DeclineTestCase(ReviewFixture):
    def test_decline_keeps_reason_message_and_wait(self, deliver):
        response = self.deny(
            reason="missing_asset",
            message="Move your Naglfar to staging.",
            cooldown_days=30,
        )
        self.assertEqual(response.status_code, 200)
        self.membership.refresh_from_db()
        self.assertEqual(self.membership.status, "inactive")
        wait = self.membership.reapply_after - timezone.now()
        self.assertEqual(wait.days, 29)
        row = TribeGroupMembershipHistory.objects.filter(
            membership=self.membership, reason="denied"
        ).get()
        self.assertEqual(row.decision_reason, "missing_asset")
        self.assertEqual(row.message, "Move your Naglfar to staging.")
        self.assertEqual(row.reapply_after, self.membership.reapply_after)

    def test_decline_dms_the_pilot(self, deliver):
        self.deny(
            reason="needs_activity",
            message="Come to a few more fleets.",
            cooldown_days=14,
        )
        delivery = NotificationDelivery.objects.get(
            user=self.pilot, notification_type="tribes.membership_declined"
        )
        message = delivery.payload["discord_message"]
        self.assertIn("Chief Main declined your application", message)
        self.assertIn("Needs more alliance activity", message)
        self.assertIn("> Come to a few more fleets.", message)
        self.assertIn(short_date(timezone.now() + timedelta(days=14)), message)
        self.assertEqual(
            delivery.payload["discord_link"]["label"], "Open Dreads"
        )

    def test_decline_without_body_still_works(self, deliver):
        response = self.client.post(
            self.url(f"memberships/{self.membership.pk}/deny"),
            **self.as_chief(),
        )
        self.assertEqual(response.status_code, 200)
        self.membership.refresh_from_db()
        self.assertIsNone(self.membership.reapply_after)

    def test_bad_wait_and_reason_are_refused(self, deliver):
        self.assertEqual(self.deny(cooldown_days=3).status_code, 400)
        self.assertEqual(self.deny(reason="rude").status_code, 400)
        self.membership.refresh_from_db()
        self.assertEqual(self.membership.status, "pending")

    def test_pilot_cannot_apply_during_the_wait(self, deliver):
        self.deny(reason="on_trial", cooldown_days=7)
        response = self.apply()
        self.assertEqual(response.status_code, 400)
        self.assertIn("apply again from", response.json()["detail"])

        TribeGroupMembership.objects.filter(pk=self.membership.pk).update(
            reapply_after=timezone.now() - timedelta(minutes=1),
            left_at=None,
        )
        self.assertEqual(self.apply().status_code, 200)

    def test_pilot_sees_the_decline_on_their_membership(self, deliver):
        self.deny(
            reason="missing_skills", message="Train up.", cooldown_days=7
        )
        response = self.client.get(
            self.url("memberships?mine=true"), **self.as_pilot()
        )
        row = response.json()[0]
        self.assertEqual(row["decision_reason"], "missing_skills")
        self.assertEqual(
            row["decision_reason_label"], "Missing required skills"
        )
        self.assertEqual(row["decision_message"], "Train up.")
        self.assertIsNotNone(row["reapply_after"])
        self.assertEqual(row["decided_by_name"], "Chief Main")

    def test_chief_list_reads_declines_in_one_query(self, deliver):
        self.deny(reason="on_trial", message="Finish trial.", cooldown_days=7)
        url = self.url("memberships?status=inactive")
        with CaptureQueriesContext(connection) as one:
            rows = self.client.get(url, **self.as_chief()).json()
        self.assertEqual(rows[0]["decision_message"], "Finish trial.")
        history = [q for q in one if "membershiphistory" in q["sql"]]
        self.assertEqual(len(history), 1)

    def test_reapplying_clears_the_old_decline(self, deliver):
        self.deny(reason="on_trial", message="Finish trial.", cooldown_days=0)
        self.assertEqual(self.apply().status_code, 200)
        row = self.client.get(
            self.url("memberships?mine=true"), **self.as_pilot()
        ).json()[0]
        self.assertEqual(row["status"], "pending")
        self.assertIsNone(row["decision_reason"])
        self.assertIsNone(row["decision_message"])
        self.assertIsNone(row["decided_by_name"])


@patch("notifications.service.deliver_notification")
class ApproveTestCase(ReviewFixture):
    def approve(self, body=None):
        return self.client.post(
            self.url(f"memberships/{self.membership.pk}/approve"),
            data=body if body is not None else {},
            content_type="application/json",
            **self.as_chief(),
        )

    def test_approve_sends_the_edited_note(self, deliver):
        self.assertEqual(
            self.approve({"note": "See you Saturday."}).status_code, 200
        )
        delivery = NotificationDelivery.objects.get(
            user=self.pilot, notification_type="tribes.membership_approved"
        )
        self.assertIn(
            "> See you Saturday.", delivery.payload["discord_message"]
        )

    def test_approve_without_note_sends_the_group_default(self, deliver):
        self.approve()
        delivery = NotificationDelivery.objects.get(
            user=self.pilot, notification_type="tribes.membership_approved"
        )
        self.assertIn(
            "Form-ups are posted in #dreads.",
            delivery.payload["discord_message"],
        )

    def test_approving_yourself_sends_no_welcome(self, deliver):
        self.membership.user = self.chief
        self.membership.save()
        self.approve()
        self.assertFalse(
            NotificationDelivery.objects.filter(
                notification_type="tribes.membership_approved"
            ).exists()
        )

    def test_welcome_note_is_a_group_setting(self, deliver):
        response = self.client.patch(
            f"{BASE_URL}/groups/{self.group.pk}/publishing",
            data={"welcome_note": "  New note.  "},
            content_type="application/json",
            **self.as_chief(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["welcome_note"], "New note.")


@patch("notifications.service.deliver_notification")
class DecideOnceTestCase(ReviewFixture):
    """Two people deciding one membership: the row is locked and read again,
    so the later one sees what the first did."""

    def send(self, action):
        url = self.url(f"memberships/{self.membership.pk}")
        if action == "delete":
            return self.client.delete(url, **self.as_chief())
        return self.client.post(
            f"{url}/{action}",
            data={},
            content_type="application/json",
            **self.as_chief(),
        )

    def set_status(self, status):
        TribeGroupMembership.objects.filter(pk=self.membership.pk).update(
            status=status
        )

    def send_while_another_lands(self, action, landed):
        """The other decision commits while this one waits for the lock."""
        real = QuerySet.select_for_update

        def lock(queryset, *args, **kwargs):
            if queryset.model is TribeGroupMembership:
                self.set_status(landed)
            return real(queryset, *args, **kwargs)

        with patch.object(QuerySet, "select_for_update", lock):
            return self.send(action)

    def test_a_decline_does_not_undo_an_approval(self, deliver):
        response = self.send_while_another_lands("deny", "active")
        self.assertEqual(response.status_code, 400)
        self.membership.refresh_from_db()
        self.assertEqual(self.membership.status, "active")
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_an_approval_does_not_undo_a_decline(self, deliver):
        response = self.send_while_another_lands("approve", "inactive")
        self.assertEqual(response.status_code, 400)
        self.membership.refresh_from_db()
        self.assertEqual(self.membership.status, "inactive")
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_removing_ends_a_membership_approved_meanwhile(self, deliver):
        response = self.send_while_another_lands("delete", "active")
        self.assertEqual(response.status_code, 200)
        row = TribeGroupMembershipHistory.objects.filter(
            membership=self.membership
        ).latest("pk")
        self.assertEqual(
            (row.from_status, row.to_status), ("active", "inactive")
        )

    def test_deciding_twice_is_refused(self, deliver):
        for first, second in (("approve", "deny"), ("deny", "approve")):
            with self.subTest(first=first, second=second):
                self.set_status("pending")
                self.assertEqual(self.send(first).status_code, 200)
                self.assertEqual(self.send(second).status_code, 400)

    def test_a_missing_membership_is_not_found(self, deliver):
        path = self.url("memberships/999999")
        for method, url in (
            ("post", f"{path}/approve"),
            ("post", f"{path}/deny"),
            ("delete", path),
        ):
            with self.subTest(url=url):
                response = getattr(self.client, method)(url, **self.as_chief())
                self.assertEqual(response.status_code, 404)

    def test_failed_role_keeps_the_application_pending(self, deliver):
        with patch(
            "tribes.signals.sync_membership_rank_auth_groups",
            side_effect=DiscordRoleAssignmentError("no role"),
        ):
            self.assertEqual(self.send("approve").status_code, 502)
        self.membership.refresh_from_db()
        self.assertEqual(self.membership.status, "pending")

    def test_failed_role_removal_leaves_the_membership_whole(self, deliver):
        self.set_status("active")
        characters = self.membership.characters.count()
        self.assertGreater(characters, 0)
        self.client.raise_request_exception = False
        with patch(
            "tribes.signals.remove_tribe_auth_groups_for_inactive_membership",
            side_effect=DiscordRoleAssignmentError("no role"),
        ):
            self.assertGreaterEqual(self.send("delete").status_code, 500)
        self.membership.refresh_from_db()
        self.assertEqual(self.membership.status, "active")
        self.assertEqual(self.membership.characters.count(), characters)


class QueueTestCase(ReviewFixture):
    def queue(self, view):
        return self.client.get(
            self.url(f"membership-queue?view={view}"),
            **self.as_chief(),
        ).json()

    def add_applicant(self, n: int):
        user = User.objects.create_user(username=f"applicant{n}")
        character = EveCharacter.objects.create(
            character_id=2000 + n,
            character_name=f"Applicant {n}",
            user=user,
            corporation_id=98000001,
        )
        EvePlayer.objects.update_or_create(
            user=user,
            defaults={"primary_character": character, "nickname": f"a{n}"},
        )
        membership = TribeGroupMembership.objects.create(
            user=user,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_PENDING,
        )
        TribeGroupMembershipCharacter.objects.create(
            membership=membership, character=character
        )

    def test_queue_queries_do_not_grow_with_rows(self):
        def query_count():
            with CaptureQueriesContext(connection) as queries:
                self.queue("requests")
            return len(queries)

        self.add_applicant(1)
        two = query_count()
        self.add_applicant(2)
        self.add_applicant(3)
        self.assertEqual(query_count(), two)

    def test_requests_view_flags_qualified(self):
        data = self.queue("requests")
        self.assertEqual(len(data["rows"]), 1)
        row = data["rows"][0]
        self.assertEqual(row["character_name"], "Lazarus Li")
        self.assertEqual(row["corporation_ticker"], "SLTAR")
        self.assertEqual(row["state"], "qualified")

    def test_a_hull_off_staging_does_not_qualify(self):
        # The main has the skills, but its only Naglfar is in Jita.
        EveCharacterAsset.objects.filter(character=self.hauler).delete()
        EveCharacterSkill.objects.filter(character=self.main).update(
            skill_level=5
        )
        row = self.queue("requests")["rows"][0]
        self.assertEqual(row["state"], "unqualified")

    def test_requests_view_reads_trial_status_with_the_rows(self):
        self.group.require_off_trial = True
        self.group.save()
        url = self.url("membership-queue?view=requests")
        with CaptureQueriesContext(connection) as queries:
            self.client.get(url, **self.as_chief())
        # The applicant's status comes joined to the rows, never on its own
        # (the chief's own access check may read theirs).
        own_read = (
            'FROM "groups_usercommunitystatus" WHERE '
            f'"groups_usercommunitystatus"."user_id" = {self.pilot.pk} '
        )
        status_reads = [q for q in queries if own_read in q["sql"]]
        self.assertEqual(status_reads, [])

    def test_members_view_flags_members_who_no_longer_qualify(self):
        self.membership.status = TribeGroupMembership.STATUS_ACTIVE
        self.membership.approved_at = timezone.now()
        self.membership.save()
        EveCharacterAsset.objects.filter(character=self.hauler).delete()
        data = self.queue("members")
        self.assertEqual(data["rows"][0]["state"], "unqualified")

    def test_inactive_view_lists_former_members_only(self):
        self.membership.status = TribeGroupMembership.STATUS_ACTIVE
        self.membership.save()
        self.membership.status = TribeGroupMembership.STATUS_INACTIVE
        self.membership.history_inactive_reason = "left"
        self.membership.left_at = timezone.now()
        self.membership.save()
        data = self.queue("inactive")
        self.assertEqual([r["state"] for r in data["rows"]], ["inactive"])

    def test_only_chiefs_see_the_queue(self):
        response = self.client.get(
            self.url("membership-queue"), **self.as_pilot()
        )
        self.assertEqual(response.status_code, 403)
        response = self.client.get(
            self.url("membership-queue?view=nope"), **self.as_chief()
        )
        self.assertEqual(response.status_code, 400)


class ReviewTestCase(ReviewFixture):
    def review(self):
        return self.client.get(
            self.url(f"memberships/{self.membership.pk}/review"),
            **self.as_chief(),
        ).json()

    def test_review_shows_each_hull_with_its_location(self):
        requirement = self.review()["requirements"][0]
        self.assertTrue(requirement["met"])
        self.assertEqual(requirement["assets_counted"], 1)
        self.assertEqual(
            [
                (a["character_name"], a["location_name"], a["counts"])
                for a in requirement["assets"]
            ],
            [
                ("Laz Hauling", "Amamake - Freeport", True),
                ("Lazarus Li", "Jita IV - Moon 4", False),
            ],
        )

    def test_hull_on_one_character_and_skills_on_another_is_not_met(self):
        # The hauler keeps the staged Naglfar but loses the skill; the main
        # has the skill (raised to 5) but its Naglfar is in Jita.
        EveCharacterSkill.objects.filter(character=self.hauler).update(
            skill_level=1
        )
        EveCharacterSkill.objects.filter(character=self.main).update(
            skill_level=5
        )
        requirement = self.review()["requirements"][0]
        self.assertTrue(requirement["assets_met"])
        self.assertTrue(requirement["skills_met"])
        self.assertFalse(requirement["met"])
        row = self.client.get(
            self.url("membership-queue?view=requests"), **self.as_chief()
        ).json()["rows"][0]
        self.assertEqual(row["state"], "unqualified")

    def test_only_chiefs_see_the_review(self):
        url = self.url(f"memberships/{self.membership.pk}/review")
        response = self.client.get(url, **self.as_pilot())
        self.assertEqual(response.status_code, 403)

    def test_a_membership_of_another_group_is_not_found(self):
        other = TribeGroup.objects.create(tribe=self.tribe, name="Carriers")
        elsewhere = TribeGroupMembership.objects.create(
            user=self.pilot,
            tribe_group=other,
            status=TribeGroupMembership.STATUS_PENDING,
        )
        response = self.client.get(
            self.url(f"memberships/{elsewhere.pk}/review"), **self.as_chief()
        )
        self.assertEqual(response.status_code, 404)

    def test_review_names_the_hull_and_the_group(self):
        review = self.review()
        self.assertEqual(review["group_name"], "Dreads")
        requirement = review["requirements"][0]
        self.assertEqual(requirement["assets_title"], "Naglfar")
        self.assertTrue(requirement["assets_on_staging"])

    def test_review_shows_each_skill_per_character(self):
        requirement = self.review()["requirements"][0]
        self.assertEqual(
            requirement["skill_characters"], ["Lazarus Li", "Laz Hauling"]
        )
        self.assertEqual(requirement["skills"][0]["minimum_level"], 4)
        self.assertEqual(requirement["skills"][0]["levels"], [3, 5])
        self.assertEqual(requirement["skills_complete"], [0, 1])

    def test_review_lists_every_character_main_first(self):
        characters = self.review()["characters"]
        self.assertEqual(
            [
                (c["character_name"], c["is_main"], c["applied"])
                for c in characters
            ],
            [
                ("Lazarus Li", True, True),
                ("Laz Hauling", False, True),
                ("Laz Scout", False, False),
            ],
        )

    @patch("notifications.service.deliver_notification")
    def test_history_leaves_out_the_current_application(self, deliver):
        self.deny(reason="missing_asset", message="Move it.", cooldown_days=0)
        self.apply()
        history = self.review()["history"]
        self.assertEqual([h["kind"] for h in history], ["denied", "applied"])
        self.assertEqual(history[0]["by_name"], "Chief Main")
        self.assertEqual(
            history[0]["reason_label"], "Missing a required ship or asset"
        )
        self.assertEqual(history[0]["message"], "Move it.")

    def test_trial_counts_a_backfilled_fleet_by_its_start(self):
        # A backfilled member row is written today (join_time is
        # auto_now_add), after the trial ended; the fleet itself flew in the
        # trial's second week.
        trial = UserCommunityStatusHistory.objects.create(
            user=self.pilot,
            from_status=None,
            to_status=UserCommunityStatus.STATUS_TRIAL,
        )
        started = timezone.now() - timedelta(days=30)
        UserCommunityStatusHistory.objects.filter(pk=trial.pk).update(
            changed_at=started
        )
        promoted = UserCommunityStatusHistory.objects.create(
            user=self.pilot,
            from_status=UserCommunityStatus.STATUS_TRIAL,
            to_status=UserCommunityStatus.STATUS_ACTIVE,
        )
        UserCommunityStatusHistory.objects.filter(pk=promoted.pk).update(
            changed_at=started + timedelta(days=21)
        )
        flown = started + timedelta(days=9)
        fleet = EveFleet.objects.create(
            type="non_strategic", start_time=flown, created_by=self.chief
        )
        instance = EveFleetInstance.objects.create(
            id=770001, eve_fleet=fleet, start_time=flown
        )
        EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=self.main.character_id,
            character_name=self.main.character_name,
            ship_type_id=NAGLFAR,
            ship_name="Naglfar",
            role="squad_member",
            role_name="Squad Member",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )
        weekly = self.review()["trial"]["weekly_fleets"]
        self.assertEqual(sum(weekly), 1)
        self.assertEqual(weekly[1], 1)

    def test_members_get_group_activity_instead_of_trial(self):
        self.membership.status = TribeGroupMembership.STATUS_ACTIVE
        self.membership.approved_at = timezone.now()
        self.membership.save()
        data = self.review()
        self.assertIsNone(data["trial"])
        self.assertEqual(data["group_activity"]["fleets"], 0)


@patch("notifications.service.deliver_notification")
class AuditLogTestCase(ReviewFixture):
    def test_audit_log_is_newest_first_with_who_and_why(self, deliver):
        self.deny(reason="other", message="Not now.", cooldown_days=7)
        rows = self.client.get(
            self.url("membership-audit"), **self.as_chief()
        ).json()
        self.assertEqual(rows[0]["kind"], "denied")
        self.assertEqual(rows[0]["pilot_name"], "Lazarus Li")
        self.assertEqual(rows[0]["by_name"], "Chief Main")
        self.assertEqual(rows[0]["message"], "Not now.")
        self.assertIsNotNone(rows[0]["reapply_after"])

    def test_only_chiefs_read_the_audit_log(self, deliver):
        response = self.client.get(
            self.url("membership-audit"), **self.as_pilot()
        )
        self.assertEqual(response.status_code, 403)


class CompareInCorpTestCase(TestCase):
    def payload(self, corp_size: int):
        users = set(range(1, corp_size + 3))
        corp = {uid: 10 if uid <= corp_size else 20 for uid in users}
        fleets = {uid: uid for uid in users}
        peers = build_peers(
            active_user_ids=users,
            member_user_ids=users,
            fleets_30d={},
            kills_30d={},
            voice_hours_30d={},
            fleets_90d=fleets,
            kills_90d={},
            voice_hours_90d={},
            primary_corp=corp,
        )
        return {"hygiene": {"peers": peers}}

    def test_compares_with_the_pilots_own_corp(self):
        result = compare_in_corp(self.payload(6), 6)
        self.assertEqual(result["scope"], "corporation")
        self.assertEqual(result["corporation_id"], 10)
        self.assertEqual(result["signals"][0]["tier"], "well_above")

    def test_small_corp_compares_with_the_alliance(self):
        self.assertEqual(
            compare_in_corp(self.payload(3), 1)["scope"], "alliance"
        )

    def test_no_data_is_none(self):
        self.assertIsNone(compare_in_corp({}, 1))


class DecisionDmTestCase(TestCase):
    def test_link_button_sits_before_mark_as_read(self):
        payload = render_membership_approved(
            {"group_name": "Dreads", "url": "https://x/g", "note": "Hi"}
        )
        row = _discord_components(payload, 5)[0]["components"]
        self.assertEqual(
            [b["label"] for b in row], ["Open Dreads", "Mark as read"]
        )

    def test_decline_without_wait_says_any_time(self):
        payload = render_membership_declined(
            {"group_name": "Dreads", "chief": "Chief", "reason": "Other"}
        )
        self.assertIn("apply again any time", payload["discord_message"])

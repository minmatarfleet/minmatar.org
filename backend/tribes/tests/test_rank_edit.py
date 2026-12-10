"""Chiefs edit their group's ranks on the site (#3001)."""

import json
from unittest.mock import patch

from celery.exceptions import Retry
from django.contrib.auth.models import Group, User
from django.db.models.signals import m2m_changed
from django.test import Client, TestCase

from audit.models import AuditEntry
from discord.exceptions import DiscordRoleAssignmentError
from discord.models import DiscordRole
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncFeatures,
)
from tribes.models import (
    TribeGroupChief,
    Tribe,
    TribeGroup,
    TribeGroupMembership,
    TribeGroupRank,
)
from tribes.tasks import SYNC_RANK_ROLE_MAX_RETRIES, sync_rank_role
from tribes.tests.test_chief_volunteers import (  # noqa: F401  # pylint: disable=unused-import
    _auth,
    _pilot,
    setUpModule,
)


class RankEditTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        people_team = Group.objects.create(name="People Team")
        clear_feature_cache()
        SyncFeatures().handle()
        clear_feature_cache()
        self.chief = _pilot("chief", 96001, "Tribe Chief")
        self.people = _pilot("people", 96002, "People Pilot")
        self.people.groups.add(people_team)
        self.pilot = _pilot("plain", 96003, "Plain Pilot")
        clear_feature_cache()
        self.tribe = Tribe.objects.create(
            name="Pulse",
            slug="pulse-ranks",
            group=Group.objects.create(name="Pulse"),
            chief=self.chief,
        )
        self.group = TribeGroup.objects.create(
            tribe=self.tribe,
            name="FCs",
            code="pulse-ranks.fcs",
            group=Group.objects.create(name="FCs"),
        )
        discord = patch("tribes.helpers.structure.DiscordClient")
        self.discord = discord.start()
        self.discord.return_value.get_roles.return_value = []
        self.addCleanup(discord.stop)
        self.base = f"/api/tribes/groups/{self.group.pk}/ranks"

    def _send(self, method, url, user, body=None):
        return getattr(self.client, method)(
            url,
            data=json.dumps(body) if body is not None else None,
            content_type="application/json",
            **(_auth(user) if user else {}),
        )

    def test_chief_adds_renames_reorders_and_removes_a_rank(self):
        body = self._send(
            "post", self.base, self.chief, {"name": "Strategic FC"}
        ).json()
        rank = body["ranks"][0]
        self.assertEqual(
            (
                rank["name"],
                rank["code"],
                rank["sort_order"],
                rank["discord_role"],
            ),
            ("Strategic FC", "strategic-fc", 10, None),
        )
        self.assertFalse(body["can_link_roles"])
        body = self._send(
            "post", self.base, self.chief, {"name": "Skirmish FC"}
        ).json()
        self.assertEqual([r["sort_order"] for r in body["ranks"]], [10, 20])

        rank_id = rank["id"]
        url = f"{self.base}/{rank_id}"
        body = self._send(
            "patch", url, self.chief, {"name": "Doctrine FC", "sort_order": 30}
        ).json()
        self.assertEqual(
            [(r["name"], r["code"]) for r in body["ranks"]],
            [("Skirmish FC", "skirmish-fc"), ("Doctrine FC", "strategic-fc")],
        )
        body = self._send("delete", url, self.chief).json()
        self.assertEqual([r["name"] for r in body["ranks"]], ["Skirmish FC"])

    def test_a_code_is_unique_in_the_group(self):
        self._send("post", self.base, self.chief, {"name": "FC", "code": "fc"})
        response = self._send(
            "post", self.base, self.chief, {"name": "Other", "code": "fc"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["detail"],
            "The group already has a rank with code fc.",
        )

    def test_a_chief_cannot_give_a_rank_a_discord_role(self):
        response = self._send(
            "post", self.base, self.chief, {"name": "FC", "discord_role": True}
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(TribeGroupRank.objects.exists())

    def test_people_team_links_a_role_and_holders_get_it(self):
        # The People Team pilot doesn't lead the group or the tribe.
        rank = TribeGroupRank.objects.create(
            tribe_group=self.group, name="Strategic FC", code="strategic"
        )
        TribeGroupMembership.objects.create(
            user=self.pilot,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_ACTIVE,
            rank=rank,
        )
        url = f"{self.base}/{rank.pk}"
        with self.captureOnCommitCallbacks(execute=True):
            body = self._send(
                "patch", url, self.people, {"discord_role": True}
            ).json()
        self.assertTrue(body["can_link_roles"])
        self.assertEqual(body["ranks"][0]["discord_role"], "FCs Strategic FC")
        self.assertEqual(body["ranks"][0]["holders"], 1)
        rank.refresh_from_db()
        self.assertTrue(self.pilot.groups.filter(pk=rank.group_id).exists())

        # Renaming the rank leaves its role's name alone.
        self._send("patch", url, self.people, {"name": "Doctrine FC"})
        rank.refresh_from_db()
        self.assertEqual(rank.group.name, "FCs Strategic FC")

        # Taking the role away takes it off the holders.
        group_id = rank.group_id
        with self.captureOnCommitCallbacks(execute=True):
            self._send("patch", url, self.people, {"discord_role": False})
        self.assertFalse(self.pilot.groups.filter(pk=group_id).exists())
        rank.refresh_from_db()
        self.assertIsNone(rank.group_id)

        # Linking again gives the same role back, whatever the rank is now
        # called.
        with self.captureOnCommitCallbacks(execute=True):
            body = self._send(
                "patch",
                url,
                self.people,
                {"discord_role": True, "role_name": "Ignored"},
            ).json()
        self.assertEqual(body["ranks"][0]["discord_role"], "FCs Strategic FC")
        rank.refresh_from_db()
        self.assertEqual(rank.group_id, group_id)
        self.assertTrue(self.pilot.groups.filter(pk=group_id).exists())

    def test_renaming_a_rank_never_renames_its_role(self):
        role = Group.objects.create(name="Strategic FC")
        # bulk_create: saving a DiscordRole would reach Discord.
        DiscordRole.objects.bulk_create(
            [DiscordRole(group=role, name="Strategic FC", role_id=9)]
        )
        rank = TribeGroupRank.objects.create(
            tribe_group=self.group,
            name="Strategic",
            code="strategic",
            group=role,
        )
        response = self._send(
            "patch",
            f"{self.base}/{rank.pk}",
            self.chief,
            {"name": "Strategic FCs"},
        )
        self.assertEqual(response.status_code, 200)
        rank.refresh_from_db()
        role.refresh_from_db()
        self.assertEqual(rank.name, "Strategic FCs")
        self.assertEqual(role.name, "Strategic FC")
        self.assertEqual(
            DiscordRole.objects.get(group=role).name, "Strategic FC"
        )

    def test_a_new_role_can_be_given_its_own_name(self):
        with self.captureOnCommitCallbacks(execute=True):
            body = self._send(
                "post",
                self.base,
                self.people,
                {
                    "name": "Strategic",
                    "discord_role": True,
                    "role_name": "Strategic FC",
                },
            ).json()
        self.assertEqual(body["ranks"][0]["discord_role"], "Strategic FC")

    def test_a_holder_without_discord_does_not_undo_the_link(self):
        rank = TribeGroupRank.objects.create(
            tribe_group=self.group, name="Strategic FC", code="strategic"
        )
        unlinked = User.objects.create(username="no-discord")
        for user in (unlinked, self.pilot):
            TribeGroupMembership.objects.create(
                user=user,
                tribe_group=self.group,
                status=TribeGroupMembership.STATUS_ACTIVE,
                rank=rank,
            )

        def refuse(instance, action, **kwargs):
            # What discord.signals does for a pilot with no DiscordUser.
            if action == "pre_add" and instance == unlinked:
                raise DiscordRoleAssignmentError("no DiscordUser")

        m2m_changed.connect(refuse, sender=User.groups.through)
        self.addCleanup(
            m2m_changed.disconnect, refuse, sender=User.groups.through
        )
        with self.captureOnCommitCallbacks(execute=True):
            response = self._send(
                "patch",
                f"{self.base}/{rank.pk}",
                self.people,
                {"discord_role": True},
            )
        self.assertEqual(response.status_code, 200)
        rank.refresh_from_db()
        self.assertIsNotNone(rank.group_id)
        self.assertTrue(self.pilot.groups.filter(pk=rank.group_id).exists())
        self.assertFalse(unlinked.groups.filter(pk=rank.group_id).exists())

    def test_a_role_name_another_group_or_role_has_is_refused(self):
        self.tribe.chief = self.people
        self.tribe.save()
        Group.objects.create(name="FCs FC")
        response = self._send(
            "post",
            self.base,
            self.people,
            {"name": "FC", "discord_role": True},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(TribeGroupRank.objects.exists())

    def test_removing_a_rank_takes_its_role_off_the_holders(self):
        role = Group.objects.create(name="FCs Strategic")
        rank = TribeGroupRank.objects.create(
            tribe_group=self.group,
            name="Strategic",
            code="strategic",
            group=role,
        )
        membership = TribeGroupMembership.objects.create(
            user=self.pilot,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_ACTIVE,
            rank=rank,
        )
        self.pilot.groups.add(role)
        url = f"{self.base}/{rank.pk}"
        # A chief can't: removing it takes the Discord role off the holders.
        self.assertEqual(
            self._send("delete", url, self.chief).status_code, 403
        )
        self.assertTrue(self.pilot.groups.filter(pk=role.pk).exists())
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(
                self._send("delete", url, self.people).status_code, 200
            )
        self.assertFalse(self.pilot.groups.filter(pk=role.pk).exists())
        membership.refresh_from_db()
        self.assertIsNone(membership.rank_id)
        self.assertEqual(membership.status, TribeGroupMembership.STATUS_ACTIVE)

    def _every_verb(self, user, status):
        rank = TribeGroupRank.objects.create(
            tribe_group=self.group, name="Kept", code="kept"
        )
        one = f"{self.base}/{rank.pk}"
        for method, url, body in (
            ("get", self.base, None),
            ("post", self.base, {"name": "X"}),
            ("patch", one, {"name": "Renamed"}),
            ("delete", one, None),
        ):
            with self.subTest(method=method):
                response = self._send(method, url, user, body)
                self.assertEqual(response.status_code, status)
        self.assertEqual(
            list(TribeGroupRank.objects.values_list("name", flat=True)),
            ["Kept"],
        )

    def test_plain_pilots_are_refused(self):
        self._every_verb(self.pilot, 403)

    def test_anonymous_is_refused(self):
        self._every_verb(None, 401)

    def test_a_chief_of_another_group_in_the_tribe_is_refused(self):
        other = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Logi",
            code="pulse-ranks.logi",
            group=Group.objects.create(name="Logi"),
        )
        TribeGroupChief.objects.create(
            tribe_group=other, region="EU", user=self.pilot
        )
        self._every_verb(self.pilot, 403)

    def test_another_groups_rank_is_not_found_and_unchanged(self):
        other = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Logi",
            code="pulse-ranks.logi",
            group=Group.objects.create(name="Logi"),
        )
        foreign = TribeGroupRank.objects.create(
            tribe_group=other, name="Lead", code="lead"
        )
        url = f"{self.base}/{foreign.pk}"
        self.assertEqual(
            self._send("patch", url, self.chief, {"name": "Mine"}).status_code,
            404,
        )
        self.assertEqual(
            self._send("delete", url, self.chief).status_code, 404
        )
        foreign.refresh_from_db()
        self.assertEqual(foreign.name, "Lead")

    def test_order_is_bounded(self):
        response = self._send(
            "post", self.base, self.chief, {"name": "X", "sort_order": 2**33}
        )
        self.assertIn(response.status_code, (400, 422))
        self.assertFalse(TribeGroupRank.objects.exists())

    def test_changes_are_audited(self):
        self._send("post", self.base, self.chief, {"name": "Strategic FC"})
        self.assertTrue(
            AuditEntry.objects.filter(
                user=self.chief, summary__startswith="Added rank Strategic FC"
            ).exists()
        )


class SyncRankRoleRetryTestCase(TestCase):
    """A pilot Discord refuses is retried on their own, with backoff."""

    def test_refused_pilots_are_retried_alone(self):
        with patch(
            "tribes.tasks.sync_rank_role_for_users", return_value=[7]
        ), patch.object(sync_rank_role, "retry", side_effect=Retry()) as retry:
            with self.assertRaises(Retry):
                sync_rank_role.apply(args=(1, [5, 7]), throw=True)
        retry.assert_called_once_with(args=(1, [7]), countdown=60)

    def test_nothing_refused_means_no_retry(self):
        with patch(
            "tribes.tasks.sync_rank_role_for_users", return_value=[]
        ), patch.object(sync_rank_role, "retry") as retry:
            sync_rank_role.apply(args=(1, [5]), throw=True)
        retry.assert_not_called()

    def test_it_gives_up_after_the_last_retry(self):
        with patch(
            "tribes.tasks.sync_rank_role_for_users", return_value=[7]
        ), patch.object(sync_rank_role, "retry") as retry, self.assertLogs(
            "tribes.tasks", "ERROR"
        ):
            sync_rank_role.apply(
                args=(1, [7]),
                retries=SYNC_RANK_ROLE_MAX_RETRIES,
                throw=True,
            )
        retry.assert_not_called()

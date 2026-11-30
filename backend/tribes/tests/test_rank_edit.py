"""Chiefs edit their group's ranks on the site (#3001)."""

import json
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.test import Client, TestCase

from audit.models import AuditEntry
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
        body = self._send(
            "patch", url, self.people, {"discord_role": True}
        ).json()
        self.assertTrue(body["can_link_roles"])
        self.assertEqual(body["ranks"][0]["discord_role"], "FCs Strategic FC")
        self.assertEqual(body["ranks"][0]["holders"], 1)
        rank.refresh_from_db()
        self.assertTrue(self.pilot.groups.filter(pk=rank.group_id).exists())

        # Renaming the rank renames its role.
        self._send("patch", url, self.people, {"name": "Doctrine FC"})
        rank.refresh_from_db()
        self.assertEqual(rank.group.name, "FCs Doctrine FC")

        # Taking the role away takes it off the holders.
        group_id = rank.group_id
        self._send("patch", url, self.people, {"discord_role": False})
        self.assertFalse(self.pilot.groups.filter(pk=group_id).exists())
        rank.refresh_from_db()
        self.assertIsNone(rank.group_id)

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

    def test_a_chief_cannot_rename_a_rank_with_a_discord_role(self):
        rank = TribeGroupRank.objects.create(
            tribe_group=self.group,
            name="Strategic",
            code="strategic",
            group=Group.objects.create(name="FCs Strategic"),
        )
        url = f"{self.base}/{rank.pk}"
        self.assertEqual(
            self._send(
                "patch", url, self.chief, {"name": "Other"}
            ).status_code,
            403,
        )
        # Reordering it is still the chief's.
        self.assertEqual(
            self._send(
                "patch", url, self.chief, {"sort_order": 5}
            ).status_code,
            200,
        )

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

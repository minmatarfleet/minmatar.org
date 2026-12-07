"""Chiefs give their group's members ranks on the site (#3317)."""

import json
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db.models.signals import m2m_changed
from django.test import Client, TestCase

from audit.models import AuditEntry
from discord.exceptions import DiscordRoleAssignmentError
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncFeatures,
)
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
    TribeGroupRank,
)
from tribes.tests.test_chief_volunteers import (  # noqa: F401  # pylint: disable=unused-import
    _auth,
    _pilot,
    setUpModule,
)


class MemberRankTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        people_team = Group.objects.create(name="People Team")
        clear_feature_cache()
        SyncFeatures().handle()
        clear_feature_cache()
        self.chief = _pilot("chief", 97001, "Tribe Chief")
        self.people = _pilot("people", 97002, "People Pilot")
        self.people.groups.add(people_team)
        self.pilot = _pilot("plain", 97003, "Plain Pilot")
        clear_feature_cache()
        self.tribe = Tribe.objects.create(
            name="Pulse",
            slug="pulse-member-ranks",
            group=Group.objects.create(name="Pulse"),
            chief=self.chief,
        )
        self.group = TribeGroup.objects.create(
            tribe=self.tribe,
            name="FCs",
            code="pulse-member-ranks.fcs",
            group=Group.objects.create(name="FCs"),
        )
        discord = patch("tribes.helpers.structure.DiscordClient")
        self.discord = discord.start()
        self.discord.return_value.get_roles.return_value = []
        self.addCleanup(discord.stop)
        self.skirmish = TribeGroupRank.objects.create(
            tribe_group=self.group, name="Skirmish FC", code="skirmish"
        )
        self.trainee = TribeGroupRank.objects.create(
            tribe_group=self.group, name="Trainee", code="trainee"
        )
        self.strategic_role = Group.objects.create(name="Strategic FC")
        self.strategic = TribeGroupRank.objects.create(
            tribe_group=self.group,
            name="Strategic FC",
            code="strategic",
            group=self.strategic_role,
        )
        self.membership = TribeGroupMembership.objects.create(
            user=self.pilot,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

    def _url(self, membership=None, group=None):
        membership = membership or self.membership
        group = group or self.group
        return (
            f"/api/tribes/groups/{group.pk}/memberships/"
            f"{membership.pk}/rank"
        )

    def _patch(self, user, rank_id, url=None):
        return self.client.patch(
            url or self._url(),
            data=json.dumps({"rank_id": rank_id}),
            content_type="application/json",
            **(_auth(user) if user else {}),
        )

    def _rank(self):
        self.membership.refresh_from_db()
        return self.membership.rank_id

    def test_chief_promotes_demotes_and_clears_a_rank(self):
        response = self._patch(self.chief, self.trainee.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "membership_id": self.membership.pk,
                "rank_id": self.trainee.pk,
                "rank_name": "Trainee",
            },
        )
        self.assertEqual(self._rank(), self.trainee.pk)

        self._patch(self.chief, self.skirmish.pk)
        self.assertEqual(self._rank(), self.skirmish.pk)

        response = self._patch(self.chief, None)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["rank_id"])
        self.assertIsNone(self._rank())

    def test_a_group_chief_can_assign(self):
        seat_holder = _pilot("seat", 97004, "Seat Chief")
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="EU", user=seat_holder
        )
        self.assertEqual(
            self._patch(seat_holder, self.trainee.pk).status_code, 200
        )
        self.assertEqual(self._rank(), self.trainee.pk)

    def test_each_change_is_audited(self):
        self._patch(self.chief, self.trainee.pk)
        self._patch(self.chief, self.skirmish.pk)
        self._patch(self.chief, None)
        summaries = list(
            AuditEntry.objects.filter(user=self.chief)
            .order_by("pk")
            .values_list("summary", flat=True)
        )
        self.assertEqual(
            summaries,
            [
                "Gave Plain Pilot rank Trainee in Pulse / FCs",
                "Moved Plain Pilot from rank Trainee to Skirmish FC "
                "in Pulse / FCs",
                "Cleared rank Skirmish FC of Plain Pilot in Pulse / FCs",
            ],
        )

    def test_the_same_rank_again_changes_nothing(self):
        self._patch(self.chief, self.trainee.pk)
        self._patch(self.chief, self.trainee.pk)
        self.assertEqual(AuditEntry.objects.filter(user=self.chief).count(), 1)

    def test_a_chief_cannot_give_a_rank_with_a_discord_role(self):
        response = self._patch(self.chief, self.strategic.pk)
        self.assertEqual(response.status_code, 403)
        self.assertIsNone(self._rank())
        self.assertFalse(
            self.pilot.groups.filter(pk=self.strategic_role.pk).exists()
        )

    def _hold_strategic(self):
        self.membership.rank = self.strategic
        self.membership.save()
        self.assertTrue(
            self.pilot.groups.filter(pk=self.strategic_role.pk).exists()
        )

    def test_a_chief_clears_a_rank_with_a_discord_role(self):
        # Product decision on #3462: chiefs may take a role rank off.
        self._hold_strategic()
        response = self._patch(self.chief, None)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self._rank())
        self.assertFalse(
            self.pilot.groups.filter(pk=self.strategic_role.pk).exists()
        )
        self.assertEqual(
            list(
                AuditEntry.objects.filter(user=self.chief).values_list(
                    "summary", flat=True
                )
            ),
            ["Cleared rank Strategic FC of Plain Pilot in Pulse / FCs"],
        )

    def test_a_chief_moves_a_member_off_a_rank_with_a_discord_role(self):
        self._hold_strategic()
        response = self._patch(self.chief, self.trainee.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._rank(), self.trainee.pk)
        self.assertFalse(
            self.pilot.groups.filter(pk=self.strategic_role.pk).exists()
        )

    def test_a_chief_cannot_move_a_member_onto_another_role_rank(self):
        doctrine_role = Group.objects.create(name="Doctrine FC")
        doctrine = TribeGroupRank.objects.create(
            tribe_group=self.group,
            name="Doctrine FC",
            code="doctrine",
            group=doctrine_role,
        )
        self._hold_strategic()
        response = self._patch(self.chief, doctrine.pk)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"],
            "Only the People Team can give a rank with a Discord role.",
        )
        self.assertEqual(self._rank(), self.strategic.pk)
        self.assertFalse(
            self.pilot.groups.filter(pk=doctrine_role.pk).exists()
        )

    def test_people_team_gives_and_takes_a_rank_with_a_role(self):
        # The People Team pilot doesn't lead the group or the tribe.
        response = self._patch(self.people, self.strategic.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._rank(), self.strategic.pk)
        self.assertTrue(
            self.pilot.groups.filter(pk=self.strategic_role.pk).exists()
        )
        self.assertEqual(self._patch(self.people, None).status_code, 200)
        self.assertIsNone(self._rank())
        self.assertFalse(
            self.pilot.groups.filter(pk=self.strategic_role.pk).exists()
        )

    def test_discord_refusing_the_role_keeps_the_old_rank(self):
        def refuse(instance, action, **kwargs):
            if action == "pre_add" and instance == self.pilot:
                raise DiscordRoleAssignmentError("no DiscordUser")

        m2m_changed.connect(refuse, sender=User.groups.through)
        self.addCleanup(
            m2m_changed.disconnect, refuse, sender=User.groups.through
        )
        response = self._patch(self.people, self.strategic.pk)
        self.assertEqual(response.status_code, 502)
        self.assertIsNone(self._rank())
        self.assertFalse(AuditEntry.objects.filter(user=self.people).exists())

    def test_another_groups_rank_is_not_found(self):
        other = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Logi",
            code="pulse-member-ranks.logi",
            group=Group.objects.create(name="Logi"),
        )
        foreign = TribeGroupRank.objects.create(
            tribe_group=other, name="Lead", code="lead"
        )
        self.assertEqual(self._patch(self.chief, foreign.pk).status_code, 404)
        self.assertIsNone(self._rank())

    def test_another_groups_membership_is_not_found(self):
        other = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Logi",
            code="pulse-member-ranks.logi",
            group=Group.objects.create(name="Logi"),
        )
        TribeGroupChief.objects.create(
            tribe_group=other, region="EU", user=self.people
        )
        # A chief of Logi can't reach an FCs membership through Logi.
        response = self._patch(
            self.chief, self.trainee.pk, url=self._url(group=other)
        )
        self.assertEqual(response.status_code, 404)
        self.assertIsNone(self._rank())

    def test_a_pending_or_former_member_holds_no_rank(self):
        for status in (
            TribeGroupMembership.STATUS_PENDING,
            TribeGroupMembership.STATUS_INACTIVE,
        ):
            TribeGroupMembership.objects.filter(pk=self.membership.pk).update(
                status=status
            )
            response = self._patch(self.chief, self.trainee.pk)
            self.assertEqual(response.status_code, 400)
            self.assertIsNone(self._rank())

    def test_plain_pilots_and_other_chiefs_are_refused(self):
        other = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Logi",
            code="pulse-member-ranks.logi",
            group=Group.objects.create(name="Logi"),
        )
        outsider = _pilot("logi", 97005, "Logi Chief")
        TribeGroupChief.objects.create(
            tribe_group=other, region="EU", user=outsider
        )
        for user in (self.pilot, outsider):
            self.assertEqual(
                self._patch(user, self.trainee.pk).status_code, 403
            )
        self.assertEqual(self._patch(None, self.trainee.pk).status_code, 401)
        self.assertIsNone(self._rank())

    def test_the_roster_carries_the_membership_id(self):
        # A hidden roster shows names to the group's managers.
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        response = self.client.get(
            f"/api/tribes/{self.tribe.pk}/groups/{self.group.pk}/roster",
            **_auth(self.chief),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()[0]["membership_id"], self.membership.pk
        )

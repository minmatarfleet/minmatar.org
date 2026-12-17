"""Tests for tribe group hub endpoints (roster, growth, showcase)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.db.models import signals as django_signals
from django.test import Client, TestCase
from django.utils import timezone

from eveonline.models import EveCharacter
from eveonline.models.characters import EvePlayer
from eveonline.models.corporations import EveCorporation
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
    TribeGroupMembershipHistory,
    TribeGroupRank,
)
from app.testing import make_token

BASE_URL = "/api/tribes"


def setUpModule():
    # pylint: disable-next=import-outside-toplevel
    from discord.signals import user_group_changed

    django_signals.m2m_changed.disconnect(
        user_group_changed,
        sender=User.groups.through,
        dispatch_uid="user_group_changed",
    )


def _grant_alliance_perm(user: User) -> None:
    content_type = ContentType.objects.get(
        app_label="eveonline", model="evecharactertag"
    )
    perm, _ = Permission.objects.get_or_create(
        codename="add_evecharactertag",
        content_type=content_type,
        defaults={"name": "Can add eve character tag"},
    )
    user.user_permissions.add(perm)


class TribeGroupRosterTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Capitals", slug="capitals")
        self.group = TribeGroup.objects.create(
            tribe=self.tribe, name="Dreads", code="capitals.dreads"
        )
        self.member = User.objects.create_user(username="member")
        self.alliance = User.objects.create_user(username="alliance")
        _grant_alliance_perm(self.alliance)
        EveCorporation.objects.create(
            corporation_id=98000001,
            name="Minmatar Fleet Academy",
        )
        EveCharacter.objects.create(
            character_id=1001,
            character_name="Dread Main",
            user=self.member,
            corporation_id=98000001,
        )
        EvePlayer.objects.create(
            user=self.member,
            nickname="member-player",
            primary_character=EveCharacter.objects.get(character_id=1001),
        )
        membership = TribeGroupMembership.objects.create(
            user=self.member,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_ACTIVE,
            approved_at=timezone.now(),
        )
        TribeGroupMembershipHistory.objects.create(
            membership=membership,
            from_status="",
            to_status=TribeGroupMembership.STATUS_ACTIVE,
            changed_by=self.alliance,
            reason="approved",
        )
        self.rank = TribeGroupRank.objects.create(
            tribe_group=self.group, name="Pilot", code="pilot", sort_order=1
        )
        membership.rank = self.rank
        membership.save(update_fields=["rank"])

    def test_guest_forbidden(self):
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/roster"
        )
        self.assertEqual(response.status_code, 401)

    def test_non_alliance_forbidden(self):
        token = make_token(self.member)
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/roster",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_alliance_sees_primary_only(self):
        token = make_token(self.alliance)
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/roster",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["primary_character_name"], "Dread Main")
        self.assertEqual(data[0]["corporation_id"], 98000001)
        self.assertEqual(data[0]["corporation_name"], "Minmatar Fleet Academy")
        self.assertEqual(data[0]["rank_code"], "pilot")
        self.assertEqual(data[0]["rank_sort_order"], 1)
        self.assertNotIn("characters", data[0])

    def test_hidden_roster_hides_names_from_alliance(self):
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        token = make_token(self.alliance)
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/roster",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_hidden_roster_visible_to_active_member(self):
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        token = make_token(self.member)
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/roster",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data[0]["primary_character_name"], "Dread Main")

    def test_hidden_roster_visible_to_group_chief(self):
        chief = User.objects.create_user(username="chief")
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=chief
        )
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        token = make_token(chief)
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/roster",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()[0]["primary_character_name"], "Dread Main"
        )

    def test_hidden_roster_names_the_chief_to_members_only(self):
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.member
        )
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        url = f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}"

        # Logged out: the seat shows as filled, but nobody is named.
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["roster_hidden"])
        self.assertIsNone(data["chief"])
        self.assertIsNone(data["acting_chief"])
        self.assertIsNone(data["chiefs"][0]["chief"])
        self.assertFalse(data["chiefs"][0]["is_open"])
        self.assertGreaterEqual(data["member_count"], 1)
        roster = self.client.get(f"{url}/roster")
        self.assertIn(roster.status_code, (401, 403))

        # Signed in with alliance roster access: the chief is named.
        token = make_token(self.alliance)
        alliance_data = self.client.get(
            url, HTTP_AUTHORIZATION=f"Bearer {token}"
        ).json()
        self.assertEqual(
            alliance_data["chief"]["character_name"], "Dread Main"
        )
        self.assertEqual(
            alliance_data["chiefs"][0]["chief"]["character_name"],
            "Dread Main",
        )

        # A member of the hidden group sees their own chief.
        token = make_token(self.member)
        member_data = self.client.get(
            url, HTTP_AUTHORIZATION=f"Bearer {token}"
        ).json()
        self.assertEqual(member_data["chief"]["character_name"], "Dread Main")

    def test_hidden_roster_hides_the_chief_from_signed_in_outsiders(self):
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.member
        )
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        # Signed in, but no roster access and not in the group.
        outsider = User.objects.create_user(username="outsider")
        data = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(outsider)}",
        ).json()
        self.assertIsNone(data["chief"])
        self.assertIsNone(data["acting_chief"])
        self.assertIsNone(data["chiefs"][0]["chief"])

    def test_hidden_roster_list_hides_the_chief_when_logged_out(self):
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.member
        )
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        url = f"{BASE_URL}/{self.tribe.pk}/groups"
        (group,) = self.client.get(url).json()
        self.assertIsNone(group["acting_chief"])
        self.assertIsNone(group["chiefs"][0]["chief"])
        self.assertFalse(group["chief_is_interim"])
        (group,) = self.client.get(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(self.alliance)}"
        ).json()
        self.assertEqual(group["acting_chief"]["character_name"], "Dread Main")
        # A member without alliance roster access sees their own chief.
        (group,) = self.client.get(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(self.member)}"
        ).json()
        self.assertEqual(group["acting_chief"]["character_name"], "Dread Main")
        # A signed-in outsider doesn't.
        outsider = User.objects.create_user(username="listoutsider")
        (group,) = self.client.get(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(outsider)}"
        ).json()
        self.assertIsNone(group["acting_chief"])
        self.assertIsNone(group["chiefs"][0]["chief"])

    def test_hidden_roster_keeps_the_interim_stand_in_public(self):
        # No group chief: the tribe chief stands in, and stays named.
        self.tribe.chief = self.member
        self.tribe.save(update_fields=["chief"])
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        data = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}"
        ).json()
        self.assertTrue(data["chief_is_interim"])
        self.assertIsNone(data["chief"])
        self.assertEqual(data["acting_chief"]["character_name"], "Dread Main")

    def test_open_roster_names_the_chief_to_everyone(self):
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.member
        )
        data = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}"
        ).json()
        self.assertEqual(data["chief"]["character_name"], "Dread Main")


class TribeGroupGrowthTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Supply", slug="supply")
        self.group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining", code="supply.mining"
        )
        self.user = User.objects.create_user(username="miner")
        membership = TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_PENDING,
        )
        # Force a historical active interval that covers completed months.
        past = timezone.now() - timedelta(days=90)
        TribeGroupMembershipHistory.objects.filter(
            membership=membership
        ).delete()
        TribeGroupMembershipHistory.objects.create(
            membership=membership,
            from_status=TribeGroupMembership.STATUS_PENDING,
            to_status=TribeGroupMembership.STATUS_ACTIVE,
            changed_at=past,
            reason="approved",
        )
        TribeGroupMembership.objects.filter(pk=membership.pk).update(
            status=TribeGroupMembership.STATUS_ACTIVE,
            approved_at=past,
        )

    def test_growth_public(self):
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/growth"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("months", data)
        self.assertIn("counts", data)
        self.assertEqual(len(data["months"]), len(data["counts"]))
        self.assertTrue(any(c > 0 for c in data["counts"]))


class TribeGroupShowcaseTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Pulse", slug="pulse")
        self.group = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Tournaments",
            code="pulse.tournaments",
        )
        self.alliance = User.objects.create_user(username="ally")
        _grant_alliance_perm(self.alliance)

    def test_guest_gets_totals_without_names(self):
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/showcase"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["manual"])
        self.assertEqual(data["contributors"], [])

    def test_alliance_manual_still_empty_contributors(self):
        token = make_token(self.alliance)
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/showcase",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["manual"])
        self.assertEqual(data["contributors"], [])

    @patch("tribes.endpoints.groups.get_tribe_group_showcase.group_showcase")
    def test_hidden_roster_strips_contributor_names(self, mock_build):
        self.group.roster_hidden = True
        self.group.save(update_fields=["roster_hidden"])
        mock_build.return_value = {
            "group_id": self.group.pk,
            "group_code": self.group.code,
            "group_name": self.group.name,
            "period": "30d",
            "period_start": "2026-09-01",
            "period_end": "2026-09-30",
            "manual": False,
            "message": "",
            "totals": {"kills": 1},
            "columns": [],
            "contributors": [
                {
                    "character_id": 1001,
                    "character_name": "Hidden Pilot",
                    "metric_key": "kills",
                    "metric_value": 1,
                }
            ],
        }
        token = make_token(self.alliance)
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/showcase",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["contributors"], [])
        self.assertEqual(data["totals"]["kills"], 1)

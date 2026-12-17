"""Tests for tribes router endpoints."""

from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.contrib.contenttypes.models import ContentType
from django.db.models import signals as django_signals
from django.test import Client, TestCase

from discord.exceptions import DiscordRoleAssignmentError
from discord.models import DiscordUser
from eveonline.models import EveCharacter
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationPreference,
)
from tribes.helpers.invitations import members_page_url
from tribes.models import (
    TribeGroupChief,
    Tribe,
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipCharacter,
    TribeGroupMembershipCharacterHistory,
    TribeGroupRank,
)
from app.testing import make_token

BASE_URL = "/api/tribes"


def setUpModule():
    """Disconnect the Discord group-change signal that requires a linked DiscordUser."""
    # pylint: disable-next=import-outside-toplevel
    from discord.signals import user_group_changed  # noqa: PLC0415

    django_signals.m2m_changed.disconnect(
        user_group_changed,
        sender=User.groups.through,
        dispatch_uid="user_group_changed",
    )


class TribesListTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(
            name="Capitals", slug="capitals", is_active=True
        )
        self.inactive = Tribe.objects.create(
            name="Old", slug="old", is_active=False
        )

    def test_list_returns_only_active(self):
        response = self.client.get(f"{BASE_URL}/")
        self.assertEqual(response.status_code, 200)
        # The Intel and Support tribes are seeded by migrations.
        slugs = [
            t["slug"]
            for t in response.json()
            if t["slug"] not in ("intel", "support")
        ]
        self.assertEqual(slugs, ["capitals"])


class TribeDetailTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Capitals", slug="capitals")

    def test_get_existing_tribe(self):
        response = self.client.get(f"{BASE_URL}/{self.tribe.pk}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["slug"], "capitals")

    def test_get_missing_tribe_returns_404(self):
        response = self.client.get(f"{BASE_URL}/99999")
        self.assertEqual(response.status_code, 404)


class TribeGroupsTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Capitals", slug="capitals")
        self.g1 = TribeGroup.objects.create(
            tribe=self.tribe, name="Dreads", is_active=True
        )
        self.g2 = TribeGroup.objects.create(
            tribe=self.tribe, name="Carriers", is_active=True
        )
        self.inactive = TribeGroup.objects.create(
            tribe=self.tribe, name="Old", is_active=False
        )

    def test_list_groups_returns_active_only(self):
        response = self.client.get(f"{BASE_URL}/{self.tribe.pk}/groups")
        self.assertEqual(response.status_code, 200)
        names = {g["name"] for g in response.json()}
        self.assertIn("Dreads", names)
        self.assertIn("Carriers", names)
        self.assertNotIn("Old", names)


class MembershipApplyTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Mining", slug="mining")
        self.tribe_group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining"
        )
        self.user = User.objects.create_user(username="miner")
        content_type = ContentType.objects.get(
            app_label="tribes", model="tribegroupmembership"
        )
        perm = Permission.objects.get(
            codename="add_tribegroupmembership", content_type=content_type
        )
        self.user.user_permissions.add(perm)
        self.token = make_token(self.user)
        self.character = EveCharacter.objects.create(
            character_id=10001, character_name="Miner One", user=self.user
        )

    def test_apply_creates_pending_membership(self):
        response = self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships",
            data={"character_ids": [self.character.pk]},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["user_id"], self.user.pk)

    def _apply(self):
        return self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships",
            data={"character_ids": [self.character.pk]},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def _make_chief(self):
        chief = User.objects.create_user(username="chief")
        DiscordUser.objects.create(id=777, discord_tag="chief#1", user=chief)
        TribeGroupChief.objects.create(
            tribe_group=self.tribe_group, region="US", user=chief
        )
        return chief

    @patch("notifications.service.deliver_notification")
    @patch("notifications.channels.DiscordClient")
    def test_apply_notifies_chief_after_commit(self, discord_cls, deliver):
        chief = self._make_chief()

        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            response = self._apply()
        self.assertEqual(response.status_code, 200)
        # Nothing is sent to Discord inside the request.
        discord_cls.assert_not_called()
        deliver.delay.assert_not_called()

        delivery = NotificationDelivery.objects.get(
            user=chief, notification_type="tribes.membership_requested"
        )
        self.assertEqual(NotificationChannel.DISCORD, delivery.channel)
        members_url = members_page_url(self.tribe_group)
        self.assertEqual(
            "**New tribe membership application** for **Mining** "
            "(Mining): miner has applied. Review it on the group's "
            "members page.",
            delivery.payload["discord_message"],
        )
        # The DM links straight to the group's pending applications.
        self.assertEqual(members_url, delivery.payload["url"])
        button = delivery.payload["discord_components"][0]["components"][0]
        self.assertEqual("Review", button["label"])
        self.assertEqual(members_url, button["url"])
        for callback in callbacks:
            callback()
        deliver.delay.assert_called_once_with(delivery.id)

    def test_chief_can_mute_application_pings(self):
        chief = self._make_chief()
        NotificationPreference.objects.create(
            user=chief,
            notification_type="tribes.membership_requested",
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        response = self._apply()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_apply_twice_returns_400(self):
        self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships",
            data={"character_ids": []},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        response = self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships",
            data={"character_ids": []},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400)

    def test_apply_requires_auth(self):
        response = self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships",
            data={"character_ids": []},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_reapply_after_inactive_resets_existing_row(self):
        """Re-applying after going inactive resets the same row to pending."""
        # First application.
        self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships",
            data={"character_ids": []},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        membership = TribeGroupMembership.objects.get(
            user=self.user, tribe_group=self.tribe_group
        )
        membership.status = TribeGroupMembership.STATUS_INACTIVE
        membership.save()

        # Re-apply.
        response = self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships",
            data={"character_ids": []},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "pending")
        # Still only one row.
        self.assertEqual(
            TribeGroupMembership.objects.filter(
                user=self.user, tribe_group=self.tribe_group
            ).count(),
            1,
        )


class MembershipApprovalTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Mining", slug="mining")
        self.tribe_group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining"
        )

        self.applicant = User.objects.create_user(username="applicant")
        self.chief = User.objects.create_user(username="chief")
        self.random = User.objects.create_user(username="random")

        TribeGroupChief.objects.create(
            tribe_group=self.tribe_group, region="US", user=self.chief
        )

        self.membership = TribeGroupMembership.objects.create(
            user=self.applicant,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_PENDING,
        )

    def test_chief_can_approve(self):
        token = make_token(self.chief)
        url = f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships/{self.membership.pk}/approve"
        response = self.client.post(url, HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(response.status_code, 200)
        self.membership.refresh_from_db()
        self.assertEqual(
            self.membership.status, TribeGroupMembership.STATUS_ACTIVE
        )

    @patch("tribes.signals.sync_membership_rank_auth_groups")
    def test_approve_without_discord_role_returns_reason_and_stays_pending(
        self, sync_groups
    ):
        """TRB-4: a failed Discord role is a plain 502, not an HTTP 500."""
        sync_groups.side_effect = DiscordRoleAssignmentError("no DiscordUser")
        token = make_token(self.chief)
        url = f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships/{self.membership.pk}/approve"
        response = self.client.post(url, HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(response.status_code, 502)
        self.assertIn("Discord server", response.json()["detail"])
        self.membership.refresh_from_db()
        self.assertEqual(
            self.membership.status, TribeGroupMembership.STATUS_PENDING
        )

    def test_random_user_cannot_approve(self):
        token = make_token(self.random)
        url = f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships/{self.membership.pk}/approve"
        response = self.client.post(url, HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(response.status_code, 403)

    def test_chief_can_deny(self):
        token = make_token(self.chief)
        url = f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships/{self.membership.pk}/deny"
        response = self.client.post(url, HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(response.status_code, 200)
        self.membership.refresh_from_db()
        self.assertEqual(
            self.membership.status, TribeGroupMembership.STATUS_INACTIVE
        )


class MembershipLeaveTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Mining", slug="mining")
        self.tribe_group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining"
        )
        self.user = User.objects.create_user(username="miner")
        self.membership = TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

    def test_user_can_leave_own_membership(self):
        token = make_token(self.user)
        url = f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships/{self.membership.pk}"
        response = self.client.delete(
            url, HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(response.status_code, 200)
        self.membership.refresh_from_db()
        self.assertEqual(
            self.membership.status, TribeGroupMembership.STATUS_INACTIVE
        )

    def test_chief_can_remove_member(self):
        chief = User.objects.create_user(username="chief")
        TribeGroupChief.objects.create(
            tribe_group=self.tribe_group, region="US", user=chief
        )

        token = make_token(chief)
        url = f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships/{self.membership.pk}"
        response = self.client.delete(
            url, HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(response.status_code, 200)
        self.membership.refresh_from_db()
        self.assertEqual(
            self.membership.status, TribeGroupMembership.STATUS_INACTIVE
        )
        self.assertEqual(self.membership.removed_by, chief)


class MembershipListTestCase(TestCase):
    """GET memberships: mine filter and gated requirement checks."""

    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Supply", slug="supply")
        self.tribe_group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining"
        )
        self.chief = User.objects.create_user(username="chief")
        self.member = User.objects.create_user(username="member")
        self.other = User.objects.create_user(username="other")
        TribeGroupChief.objects.create(
            tribe_group=self.tribe_group, region="US", user=self.chief
        )

        self.member_membership = TribeGroupMembership.objects.create(
            user=self.member,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        self.other_membership = TribeGroupMembership.objects.create(
            user=self.other,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        self.member_character = EveCharacter.objects.create(
            character_id=30001,
            character_name="Member Main",
            user=self.member,
        )
        TribeGroupMembershipCharacter.objects.create(
            membership=self.member_membership,
            character=self.member_character,
        )

        self.list_url = f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}/memberships"

    def test_chief_list_returns_all_without_requirement_status_by_default(
        self,
    ):
        token = make_token(self.chief)
        response = self.client.get(
            self.list_url, HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 2)
        for row in data:
            for character in row["characters"]:
                self.assertIsNone(character.get("qualifies"))
                self.assertIsNone(character.get("missing_skills"))
                self.assertIsNone(character.get("missing_assets"))

    def test_mine_returns_only_caller_membership_with_characters(self):
        token = make_token(self.chief)
        # Chief has no membership of their own — empty list.
        response = self.client.get(
            f"{self.list_url}?mine=true",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

        token = make_token(self.member)
        response = self.client.get(
            f"{self.list_url}?mine=true",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["user_id"], self.member.pk)
        self.assertEqual(len(data[0]["characters"]), 1)
        self.assertEqual(
            data[0]["characters"][0]["character_id"],
            self.member_character.character_id,
        )
        self.assertIsNone(data[0]["characters"][0].get("qualifies"))

    def test_include_requirements_adds_qualify_flags_for_chief(self):
        token = make_token(self.chief)
        response = self.client.get(
            f"{self.list_url}?include_requirements=true",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        member_row = next(r for r in data if r["user_id"] == self.member.pk)
        self.assertEqual(len(member_row["characters"]), 1)
        # No group requirements configured → qualifies is True.
        self.assertTrue(member_row["characters"][0]["qualifies"])

    def test_member_cannot_force_full_roster_via_include_requirements(self):
        token = make_token(self.member)
        response = self.client.get(
            f"{self.list_url}?include_requirements=true",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["user_id"], self.member.pk)


class MembershipCharacterTestCase(TestCase):
    """Tests for committing and removing characters from a membership."""

    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Mining", slug="mining")
        self.tribe_group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining"
        )
        self.user = User.objects.create_user(username="miner")
        self.token = make_token(self.user)
        self.membership = TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        self.character = EveCharacter.objects.create(
            character_id=20001, character_name="Miner Two", user=self.user
        )

    def _add_character(self):
        return self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}"
            f"/memberships/{self.membership.pk}/characters",
            data={"character_id": self.character.character_id},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_add_character_creates_roster_link_and_history(self):
        response = self._add_character()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            TribeGroupMembershipCharacter.objects.filter(
                membership=self.membership, character=self.character
            ).exists()
        )
        self.assertTrue(
            TribeGroupMembershipCharacterHistory.objects.filter(
                membership=self.membership,
                character=self.character,
                action=TribeGroupMembershipCharacterHistory.ACTION_ADDED,
            ).exists()
        )

    def test_remove_character_deletes_roster_link_and_writes_history(self):
        self._add_character()
        url = (
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}"
            f"/memberships/{self.membership.pk}/characters/{self.character.character_id}"
        )
        response = self.client.delete(
            url, HTTP_AUTHORIZATION=f"Bearer {self.token}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            TribeGroupMembershipCharacter.objects.filter(
                membership=self.membership, character=self.character
            ).exists()
        )
        self.assertTrue(
            TribeGroupMembershipCharacterHistory.objects.filter(
                membership=self.membership,
                character=self.character,
                action=TribeGroupMembershipCharacterHistory.ACTION_REMOVED,
            ).exists()
        )

    def test_add_duplicate_character_returns_400(self):
        self._add_character()
        response = self._add_character()
        self.assertEqual(response.status_code, 400)


class CurrentUserTribesTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Mining", slug="mining")
        self.tribe_group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining"
        )
        self.user = User.objects.create_user(username="miner")
        TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

    def test_current_returns_user_tribes(self):
        token = make_token(self.user)
        response = self.client.get(
            f"{BASE_URL}/current", HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["slug"], "mining")

    def test_current_requires_auth(self):
        response = self.client.get(f"{BASE_URL}/current")
        self.assertEqual(response.status_code, 401)


class TribeGroupRankApiTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Pulse", slug="pulse")
        self.tribe_group = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Fleet Commanders",
            code="pulse.fleet-commanders",
        )
        self.rank = TribeGroupRank.objects.create(
            tribe_group=self.tribe_group,
            code="strategic",
            name="Strategic FC",
            sort_order=0,
        )
        self.chief = User.objects.create_user(username="chief")
        self.member = User.objects.create_user(username="member")
        TribeGroupChief.objects.create(
            tribe_group=self.tribe_group, region="US", user=self.chief
        )
        self.membership = TribeGroupMembership.objects.create(
            user=self.member,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

    def test_group_detail_includes_ranks(self):
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.tribe_group.pk}"
        )
        self.assertEqual(response.status_code, 200)
        ranks = response.json()["ranks"]
        self.assertEqual(len(ranks), 1)
        self.assertEqual(ranks[0]["code"], "strategic")

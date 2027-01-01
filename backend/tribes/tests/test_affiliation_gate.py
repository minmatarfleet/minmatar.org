"""Tests for per-group affiliation allowlists on tribe apply/offboarding."""

from django.contrib.auth.models import Group, User
from django.db.models import signals as django_signals
from django.test import Client, TestCase, TransactionTestCase

from discord.exceptions import DiscordRoleAssignmentError
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from eveonline.signals import populate_eve_character_public_data
from groups.helpers.feature_access import (
    clear_feature_cache,
    get_user_feature_codes,
)
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import (
    AffiliationType,
    PilotFeature,
    UserAffiliation,
    UserCommunityStatus,
)
from groups.tasks import _update_affiliation_for_user
from tribes.helpers.chief_membership import (
    ensure_tribe_chiefs_have_group_memberships,
)
from tribes.helpers.offboarding import (
    inactivate_tribe_membership,
    offboard_tribe_memberships_without_feature,
    restore_memberships_after_leave,
)
from tribes.models import (
    TribeConfigChange,
    TribeGroupChief,
    Tribe,
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipHistory,
    TribeGroupRank,
)
from tribes.tasks import remove_tribe_members_without_permission
from app.testing import make_token

BASE_URL = "/api/tribes"


def setUpModule():
    # pylint: disable-next=import-outside-toplevel
    from discord.signals import user_group_changed  # noqa: PLC0415

    django_signals.m2m_changed.disconnect(
        user_group_changed,
        sender=User.groups.through,
        dispatch_uid="user_group_changed",
    )


class TribeGroupAffiliationGateTestCase(TestCase):
    def setUp(self):
        django_signals.post_save.disconnect(
            sender=Group,
            dispatch_uid="group_post_save",
        )
        clear_feature_cache()
        SyncCommand().handle()
        self.client = Client()

        self.alliance = AffiliationType.objects.create(
            name="Alliance",
            group=Group.objects.create(name="Alliance Aff Gate"),
            priority=100,
            default=False,
        )
        self.associate = AffiliationType.objects.create(
            name="Associate",
            group=Group.objects.create(name="Associate Aff Gate"),
            priority=90,
            default=False,
        )
        self.militia = AffiliationType.objects.create(
            name="Militia",
            group=Group.objects.create(name="Militia Aff Gate"),
            priority=80,
            default=False,
        )

        feature = PilotFeature.objects.get(code="tribes.apply")
        feature.affiliations.set([self.alliance, self.associate])
        feature.tribe_groups.clear()
        feature.legacy_permission = ""
        feature.save(update_fields=["legacy_permission"])
        clear_feature_cache()

        self.tribe = Tribe.objects.create(name="Capitals", slug="capitals-aff")
        self.alliance_only = TribeGroup.objects.create(
            tribe=self.tribe, name="Dreads", code="capitals.dreads-aff"
        )
        self.alliance_only.allowed_affiliations.set([self.alliance])
        self.open_group = TribeGroup.objects.create(
            tribe=self.tribe, name="Carriers", code="capitals.carriers-aff"
        )
        self.open_group.allowed_affiliations.set(
            [self.alliance, self.associate]
        )

        self.user = User.objects.create_user(username="aff_gate_user")
        UserAffiliation.objects.create(
            user=self.user, affiliation=self.alliance
        )
        self.token = make_token(self.user)

    def tearDown(self):
        clear_feature_cache()

    def test_apply_denied_when_affiliation_not_allowed(self):
        UserAffiliation.objects.filter(user=self.user).delete()
        UserAffiliation.objects.create(
            user=self.user, affiliation=self.associate
        )
        response = self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.alliance_only.pk}/memberships",
            data={"character_ids": []},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["feature"], "tribes.apply")

    def test_apply_allowed_for_matching_affiliation(self):
        response = self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.alliance_only.pk}/memberships",
            data={"character_ids": []},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "pending")

    def test_group_schema_includes_can_apply_and_affiliations(self):
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.alliance_only.pk}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["can_apply"])
        self.assertFalse(data["can_manage"])
        names = {a["name"] for a in data["allowed_affiliations"]}
        self.assertEqual(names, {"Alliance"})

        UserAffiliation.objects.filter(user=self.user).delete()
        UserAffiliation.objects.create(
            user=self.user, affiliation=self.militia
        )
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.alliance_only.pk}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertFalse(response.json()["can_apply"])
        self.assertFalse(response.json()["can_manage"])

    def test_group_schema_can_manage_for_group_chief(self):
        TribeGroupChief.objects.create(
            tribe_group=self.alliance_only, region="US", user=self.user
        )
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.alliance_only.pk}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["can_manage"])

    def test_group_schema_can_manage_for_superuser(self):
        """The site shows superusers the manage controls from this flag."""
        superuser = User.objects.create_user(
            username="aff_gate_superuser", is_superuser=True
        )
        response = self.client.get(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.alliance_only.pk}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(superuser)}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["can_manage"])

    def test_offboard_only_ineligible_memberships(self):
        alliance_membership = TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.alliance_only,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        open_membership = TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.open_group,
            status=TribeGroupMembership.STATUS_PENDING,
        )

        django_signals.post_save.disconnect(
            sender=UserAffiliation,
            dispatch_uid="user_affiliation_post_save",
        )
        django_signals.post_delete.disconnect(
            sender=UserAffiliation,
            dispatch_uid="user_affiliation_post_delete",
        )
        try:
            UserAffiliation.objects.filter(user=self.user).delete()
            UserAffiliation.objects.create(
                user=self.user, affiliation=self.associate
            )
            count = offboard_tribe_memberships_without_feature(self.user)
        finally:
            # pylint: disable-next=import-outside-toplevel
            from groups.signals import (  # noqa: PLC0415
                user_affiliation_post_delete,
                user_affiliation_post_save,
            )

            django_signals.post_save.connect(
                user_affiliation_post_save,
                sender=UserAffiliation,
                dispatch_uid="user_affiliation_post_save",
            )
            django_signals.post_delete.connect(
                user_affiliation_post_delete,
                sender=UserAffiliation,
                dispatch_uid="user_affiliation_post_delete",
            )

        self.assertEqual(count, 1)
        alliance_membership.refresh_from_db()
        open_membership.refresh_from_db()
        self.assertEqual(
            alliance_membership.status, TribeGroupMembership.STATUS_INACTIVE
        )
        history = TribeGroupMembershipHistory.objects.filter(
            membership=alliance_membership,
            to_status=TribeGroupMembership.STATUS_INACTIVE,
        ).latest("changed_at")
        self.assertEqual(history.reason, "removed")
        self.assertEqual(
            open_membership.status, TribeGroupMembership.STATUS_PENDING
        )

    def test_deleting_affiliation_inactivates_ineligible_membership(self):
        membership = TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.alliance_only,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        with self.captureOnCommitCallbacks(execute=True):
            UserAffiliation.objects.filter(user=self.user).delete()
        membership.refresh_from_db()
        self.assertEqual(
            membership.status, TribeGroupMembership.STATUS_INACTIVE
        )

    def _change_affiliation(self, affiliation=None):
        with self.captureOnCommitCallbacks(execute=True):
            UserAffiliation.objects.filter(user=self.user).delete()
            if affiliation is not None:
                UserAffiliation.objects.create(
                    user=self.user, affiliation=affiliation
                )

    def _lead(self, group):
        TribeGroupChief.objects.create(tribe_group=group, user=self.user)

    def _led_group_ids(self):
        return set(
            TribeGroupChief.objects.filter(user=self.user).values_list(
                "tribe_group_id", flat=True
            )
        )

    def test_group_chief_seat_ends_with_the_right_to_join(self):
        self._lead(self.alliance_only)
        self._lead(self.open_group)
        self._change_affiliation(self.associate)
        self.assertEqual(self._led_group_ids(), {self.open_group.pk})
        change = TribeConfigChange.objects.get(action="chief_left")
        self.assertEqual(change.tribe_group, self.alliance_only)
        self.assertEqual(change.before, {"chief_user_id": self.user.pk})

    def test_tribe_chief_stays_while_one_group_is_open_to_them(self):
        Tribe.objects.filter(pk=self.tribe.pk).update(chief=self.user)
        self._change_affiliation(self.associate)
        self.tribe.refresh_from_db()
        self.assertEqual(self.tribe.chief, self.user)
        self._change_affiliation()
        self.tribe.refresh_from_db()
        self.assertIsNone(self.tribe.chief)

    def test_tribe_without_active_groups_keeps_its_chief(self):
        empty = Tribe.objects.create(
            name="Empty", slug="empty-aff", chief=self.user
        )
        self._change_affiliation()
        empty.refresh_from_db()
        self.assertEqual(empty.chief, self.user)

    def test_superuser_keeps_their_seats(self):
        User.objects.filter(pk=self.user.pk).update(is_superuser=True)
        self._lead(self.alliance_only)
        self._change_affiliation()
        self.assertEqual(self._led_group_ids(), {self.alliance_only.pk})

    def test_task_empties_seats_of_chiefs_without_a_membership(self):
        # Seats that outlived the affiliation before the signal emptied them.
        UserAffiliation.objects.filter(user=self.user).delete()
        self._lead(self.alliance_only)
        Tribe.objects.filter(pk=self.tribe.pk).update(chief=self.user)
        remove_tribe_members_without_permission()
        self.tribe.refresh_from_db()
        self.assertIsNone(self.tribe.chief)
        self.assertEqual(self._led_group_ids(), set())

    def _check_with_status(self, status):
        UserCommunityStatus.objects.create(user=self.user, status=status)
        self._lead(self.alliance_only)
        Tribe.objects.filter(pk=self.tribe.pk).update(chief=self.user)
        remove_tribe_members_without_permission()
        self.tribe.refresh_from_db()

    def test_chief_on_leave_keeps_their_seats(self):
        self._check_with_status(UserCommunityStatus.STATUS_ON_LEAVE)
        self.assertEqual(self.tribe.chief, self.user)
        self.assertEqual(self._led_group_ids(), {self.alliance_only.pk})

    def test_chief_who_leaves_while_on_leave_loses_their_seats(self):
        UserAffiliation.objects.filter(user=self.user).delete()
        self._check_with_status(UserCommunityStatus.STATUS_ON_LEAVE)
        self.assertIsNone(self.tribe.chief)
        self.assertEqual(self._led_group_ids(), set())

    def test_alumni_lose_their_seats(self):
        self._check_with_status(UserCommunityStatus.STATUS_ALUMNI)
        self.assertIsNone(self.tribe.chief)
        self.assertEqual(self._led_group_ids(), set())

    def _membership(self, group, status=TribeGroupMembership.STATUS_ACTIVE):
        return TribeGroupMembership.objects.create(
            user=self.user, tribe_group=group, status=status
        )

    def _set_status(self, status):
        row, _ = UserCommunityStatus.objects.get_or_create(user=self.user)
        row.status = status
        with self.captureOnCommitCallbacks(execute=True):
            row.save()

    def _go_on_leave(self):
        self._set_status(UserCommunityStatus.STATUS_ON_LEAVE)
        remove_tribe_members_without_permission()

    def _assert_status(self, membership, status):
        membership.refresh_from_db()
        self.assertEqual(membership.status, status)

    def test_back_from_leave_gets_tribes_roles_and_rank_back(self):
        role = Group.objects.create(name="Dreads role")
        rank_role = Group.objects.create(name="Dreads rank role")
        self.alliance_only.group = role
        self.alliance_only.save()
        rank = TribeGroupRank.objects.create(
            tribe_group=self.alliance_only, name="Veteran", group=rank_role
        )
        member = self._membership(self.alliance_only)
        member.rank = rank
        member.save()
        applied = self._membership(
            self.open_group, TribeGroupMembership.STATUS_PENDING
        )
        self._go_on_leave()
        # Leave still takes the roles away while it lasts.
        self._assert_status(member, TribeGroupMembership.STATUS_INACTIVE)
        self._assert_status(applied, TribeGroupMembership.STATUS_INACTIVE)
        self.assertFalse(self.user.groups.filter(pk=role.pk).exists())

        self._set_status(UserCommunityStatus.STATUS_ACTIVE)
        self._assert_status(member, TribeGroupMembership.STATUS_ACTIVE)
        self._assert_status(applied, TribeGroupMembership.STATUS_PENDING)
        self.assertIsNone(member.left_at)
        self.assertEqual(
            set(
                self.user.groups.filter(
                    pk__in=[role.pk, rank_role.pk]
                ).values_list("pk", flat=True)
            ),
            {role.pk, rank_role.pk},
        )

    def test_back_from_leave_to_trial_gets_tribes_back(self):
        member = self._membership(self.alliance_only)
        self._go_on_leave()
        self._set_status(UserCommunityStatus.STATUS_TRIAL)
        self._assert_status(member, TribeGroupMembership.STATUS_ACTIVE)

    def test_leave_to_alumni_gives_nothing_back(self):
        member = self._membership(self.alliance_only)
        self._go_on_leave()
        self._set_status(UserCommunityStatus.STATUS_ALUMNI)
        self._assert_status(member, TribeGroupMembership.STATUS_INACTIVE)

    def test_back_from_leave_only_to_groups_still_open_to_them(self):
        closed = self._membership(self.alliance_only)
        still_open = self._membership(self.open_group)
        self._go_on_leave()
        UserAffiliation.objects.filter(user=self.user).update(
            affiliation=self.associate
        )
        self._set_status(UserCommunityStatus.STATUS_ACTIVE)
        self._assert_status(closed, TribeGroupMembership.STATUS_INACTIVE)
        self._assert_status(still_open, TribeGroupMembership.STATUS_ACTIVE)

    def test_places_ended_by_a_person_or_before_leave_stay_ended(self):
        before = self._membership(self.open_group)
        inactivate_tribe_membership(before)
        by_chief = self._membership(self.alliance_only)
        self._set_status(UserCommunityStatus.STATUS_ON_LEAVE)
        by_chief.history_changed_by = User.objects.create_user("aff_chief")
        inactivate_tribe_membership(by_chief)
        self._set_status(UserCommunityStatus.STATUS_ACTIVE)
        self._assert_status(before, TribeGroupMembership.STATUS_INACTIVE)
        self._assert_status(by_chief, TribeGroupMembership.STATUS_INACTIVE)

    def test_second_leave_does_not_bring_back_what_ended_between(self):
        self._go_on_leave()
        self._set_status(UserCommunityStatus.STATUS_ACTIVE)
        member = self._membership(self.alliance_only)
        inactivate_tribe_membership(member)
        self._go_on_leave()
        self._set_status(UserCommunityStatus.STATUS_ACTIVE)
        self._assert_status(member, TribeGroupMembership.STATUS_INACTIVE)

    def _end_through_site(self, membership, user):
        response = self.client.delete(
            f"{BASE_URL}/{self.tribe.pk}/groups/{membership.tribe_group_id}"
            f"/memberships/{membership.pk}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )
        self.assertEqual(response.status_code, 200)

    def test_leaving_or_removed_during_leave_stays_ended(self):
        left = self._membership(self.alliance_only)
        removed = self._membership(self.open_group)
        self._go_on_leave()
        # Both were already ended by the clean-up.
        self._end_through_site(left, self.user)
        self._end_through_site(
            removed, User.objects.create_superuser("aff_leave_admin")
        )
        self._set_status(UserCommunityStatus.STATUS_ACTIVE)
        self._assert_status(left, TribeGroupMembership.STATUS_INACTIVE)
        self._assert_status(removed, TribeGroupMembership.STATUS_INACTIVE)

    def test_discord_refusing_one_role_is_tried_again(self):
        refused = self._membership(self.alliance_only)
        fine = self._membership(self.open_group)
        self._go_on_leave()
        UserCommunityStatus.objects.filter(user=self.user).update(
            status=UserCommunityStatus.STATUS_ACTIVE
        )
        user = User.objects.get(pk=self.user.pk)

        def refuse(sender, instance, **kwargs):
            if instance.pk == refused.pk:
                raise DiscordRoleAssignmentError("no")

        django_signals.post_save.connect(refuse, sender=TribeGroupMembership)
        try:
            with self.assertRaises(DiscordRoleAssignmentError):
                restore_memberships_after_leave(user)
        finally:
            django_signals.post_save.disconnect(
                refuse, sender=TribeGroupMembership
            )
        self._assert_status(refused, TribeGroupMembership.STATUS_INACTIVE)
        self._assert_status(fine, TribeGroupMembership.STATUS_ACTIVE)
        self.assertEqual(restore_memberships_after_leave(user), 1)
        self._assert_status(refused, TribeGroupMembership.STATUS_ACTIVE)

    def test_clean_up_that_read_the_pilot_on_leave_keeps_them(self):
        """The pilot comes back while the clean-up is working on them."""
        member = self._membership(self.alliance_only)
        self._set_status(UserCommunityStatus.STATUS_ON_LEAVE)
        stale = User.objects.select_related("community_status").get(
            pk=self.user.pk
        )
        self._set_status(UserCommunityStatus.STATUS_ACTIVE)
        self.assertEqual(offboard_tribe_memberships_without_feature(stale), 0)
        self._assert_status(member, TribeGroupMembership.STATUS_ACTIVE)

    def test_back_from_leave_while_applications_are_off(self):
        self.open_group.allowed_affiliations.clear()
        member = self._membership(self.open_group)
        self._go_on_leave()
        self._switch_applications_off()
        self._set_status(UserCommunityStatus.STATUS_ACTIVE)
        self._assert_status(member, TribeGroupMembership.STATUS_ACTIVE)

    def _switch_applications_off(self):
        feature = PilotFeature.objects.get(code="tribes.apply")
        feature.is_active = False
        feature.save(update_fields=["is_active"])

    def test_switching_applications_off_removes_nobody(self):
        # One group with its own affiliations, one with the feature's.
        self.open_group.allowed_affiliations.clear()
        own = self._membership(self.alliance_only)
        inherited = self._membership(self.open_group)
        self._lead(self.open_group)
        Tribe.objects.filter(pk=self.tribe.pk).update(chief=self.user)
        self._switch_applications_off()
        remove_tribe_members_without_permission()
        self._assert_status(own, TribeGroupMembership.STATUS_ACTIVE)
        self._assert_status(inherited, TribeGroupMembership.STATUS_ACTIVE)
        self.assertEqual(self._led_group_ids(), {self.open_group.pk})
        self.tribe.refresh_from_db()
        self.assertEqual(self.tribe.chief, self.user)

    def test_switch_off_still_refuses_applications(self):
        self._switch_applications_off()
        response = self.client.post(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.open_group.pk}/memberships",
            data={"character_ids": []},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("tribes.apply", get_user_feature_codes(self.user))

    def test_leaving_the_alliance_ends_places_while_switched_off(self):
        member = self._membership(self.alliance_only)
        self._lead(self.alliance_only)
        self._switch_applications_off()
        self._change_affiliation()
        self._assert_status(member, TribeGroupMembership.STATUS_INACTIVE)
        self.assertEqual(self._led_group_ids(), set())

    def test_chief_on_leave_keeps_seat_while_switched_off(self):
        self.open_group.allowed_affiliations.clear()
        self._lead(self.open_group)
        self._switch_applications_off()
        self._go_on_leave()
        self.assertEqual(self._led_group_ids(), {self.open_group.pk})

    def test_log_says_automatic_when_a_seat_ends_by_itself(self):
        self._lead(self.alliance_only)
        self._change_affiliation()
        admin = User.objects.create_superuser(username="aff_log_admin")
        response = self.client.get(
            f"{BASE_URL}/config-log",
            HTTP_AUTHORIZATION=f"Bearer {make_token(admin)}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('"user_name": "Automatic"', response.content.decode())

    def test_tribe_chief_joins_only_groups_open_to_them(self):
        Tribe.objects.filter(pk=self.tribe.pk).update(chief=self.user)
        self._change_affiliation(self.associate)
        ensure_tribe_chiefs_have_group_memberships()
        self.assertEqual(
            list(
                TribeGroupMembership.objects.filter(
                    user=self.user, status=TribeGroupMembership.STATUS_ACTIVE
                ).values_list("tribe_group_id", flat=True)
            ),
            [self.open_group.pk],
        )

    def test_user_delete_with_open_membership_removes_history(self):
        """Deleting a user removes membership history with the membership."""
        TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.alliance_only,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        user_id = self.user.id
        self.user.delete()
        self.assertFalse(User.objects.filter(id=user_id).exists())
        self.assertFalse(
            TribeGroupMembership.objects.filter(user_id=user_id).exists()
        )
        self.assertFalse(
            TribeGroupMembershipHistory.objects.filter(
                membership__user_id=user_id
            ).exists()
        )


def _affiliation_rule(affiliation, character_ids=()):
    return {
        "affiliation": affiliation,
        "character_ids": set(character_ids),
        "corp_ids": set(),
        "alliance_ids": set(),
        "faction_ids": set(),
    }


class AffiliationSwapKeepsApplicationsTestCase(TransactionTestCase):
    """Affiliation replacement commits before tribe applications are reviewed.

    TestCase wraps the test in a transaction, so on_commit never sees a
    real commit boundary. This case commits, which is what hid the gap.
    """

    databases = {"default"}

    def setUp(self):
        django_signals.post_save.disconnect(
            sender=Group,
            dispatch_uid="group_post_save",
        )
        django_signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        clear_feature_cache()
        SyncCommand().handle()

        self.alliance = AffiliationType.objects.create(
            name="Alliance",
            group=Group.objects.create(name="Alliance Swap Gate"),
            priority=100,
            default=False,
        )
        self.associate = AffiliationType.objects.create(
            name="Associate",
            group=Group.objects.create(name="Associate Swap Gate"),
            priority=90,
            default=False,
        )

        feature = PilotFeature.objects.get(code="tribes.apply")
        feature.affiliations.set([self.alliance, self.associate])
        feature.tribe_groups.clear()
        feature.legacy_permission = ""
        feature.save(update_fields=["legacy_permission"])
        clear_feature_cache()

        self.tribe = Tribe.objects.create(name="Supply", slug="supply-swap")
        self.alliance_only = TribeGroup.objects.create(
            tribe=self.tribe, name="Dreads", code="supply.dreads-swap"
        )
        self.alliance_only.allowed_affiliations.set([self.alliance])
        self.open_group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining", code="supply.mining-swap"
        )
        self.open_group.allowed_affiliations.set(
            [self.alliance, self.associate]
        )

        self.user = User.objects.create_user(username="aff_swap_user")
        self.character = EveCharacter.objects.create(
            character_id=88001001,
            character_name="Swap Pilot",
            user=self.user,
        )
        set_primary_character(self.user, self.character)

    def tearDown(self):
        django_signals.post_save.connect(
            populate_eve_character_public_data,
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        clear_feature_cache()

    def _pending(self, group):
        return TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_PENDING,
        )

    def test_promotion_keeps_applications_the_new_affiliation_allows(self):
        UserAffiliation.objects.create(
            user=self.user, affiliation=self.associate
        )
        kept = self._pending(self.open_group)
        also_kept = self._pending(self.alliance_only)

        _update_affiliation_for_user(
            self.user,
            [
                _affiliation_rule(
                    self.alliance, [self.character.character_id]
                ),
                _affiliation_rule(self.associate),
            ],
        )

        kept.refresh_from_db()
        also_kept.refresh_from_db()
        self.assertEqual(
            UserAffiliation.objects.get(user=self.user).affiliation_id,
            self.alliance.id,
        )
        self.assertEqual(kept.status, TribeGroupMembership.STATUS_PENDING)
        # The group is alliance-only, and the new affiliation is Alliance.
        self.assertEqual(also_kept.status, TribeGroupMembership.STATUS_PENDING)

    def test_demotion_drops_only_groups_the_new_affiliation_cannot_join(self):
        UserAffiliation.objects.create(
            user=self.user, affiliation=self.alliance
        )
        kept = self._pending(self.open_group)
        dropped = self._pending(self.alliance_only)

        _update_affiliation_for_user(
            self.user,
            [
                _affiliation_rule(self.alliance),
                _affiliation_rule(
                    self.associate, [self.character.character_id]
                ),
            ],
        )

        kept.refresh_from_db()
        dropped.refresh_from_db()
        self.assertEqual(
            UserAffiliation.objects.get(user=self.user).affiliation_id,
            self.associate.id,
        )
        self.assertEqual(kept.status, TribeGroupMembership.STATUS_PENDING)
        self.assertEqual(dropped.status, TribeGroupMembership.STATUS_INACTIVE)

"""visible_group_ids and user_can_manage_group answer per user, whatever
the call order and however chief seats are read (#3529)."""

from django.contrib.auth.models import AnonymousUser
from django.test import override_settings

from app.test import TestCase
from eveonline.models import EveCharacter
from groups.helpers.feature_access import clear_feature_cache, feature_batch
from tribes.helpers.permissions import user_can_manage_group
from tribes.helpers.publishing import visible_group_ids
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)
from tribes.tests.publishing_fixtures import (
    add_member,
    make_tribe_group,
    make_user,
)

EXECUTOR_CHARACTER_ID = 95000777


@override_settings(ALLIANCE_EXECUTOR_CHARACTER_ID=EXECUTOR_CHARACTER_ID)
class VisibleGroupIdsTests(TestCase):
    def setUp(self):
        super().setUp()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        # Capitals has no tribe chief; Supply has one.
        self.dreads = make_tribe_group(
            "Dreads", "capitals.dreads", role_id=None
        )
        self.carriers = make_tribe_group(
            "Carriers", "capitals.carriers", role_id=None
        )
        self.supply = Tribe.objects.create(name="Supply", slug="supply")
        self.supply_chief = make_user("supply_chief")
        self.supply.chief = self.supply_chief
        self.supply.save()
        self.mining = make_tribe_group(
            "Mining",
            "supply.mining",
            tribe=self.supply,
            role_id=None,
            group_channel_id=None,
        )
        # Seeded by migrations (Support: Recon, Diplomacy, Structures); its
        # tribe has no chief.
        self.seeded = set(
            TribeGroup.objects.filter(tribe__slug="support").values_list(
                "pk", flat=True
            )
        )
        self.everything = {
            *self.seeded,
            self.dreads.pk,
            self.carriers.pk,
            self.mining.pk,
        }

    def test_anonymous_and_signed_out_see_nothing(self):
        self.assertEqual(visible_group_ids(AnonymousUser()), frozenset())
        self.assertEqual(visible_group_ids(None), frozenset())
        self.assertFalse(user_can_manage_group(AnonymousUser(), self.dreads))

    def test_superuser_sees_every_group_and_manages_each(self):
        root = make_user("root")
        root.is_superuser = True
        root.save()
        self.assertEqual(visible_group_ids(root), self.everything)
        for group in (self.dreads, self.carriers, self.mining):
            self.assertTrue(user_can_manage_group(root, group))

    def test_members_see_their_groups_and_pending_applicants_none(self):
        member = make_user("member")
        add_member(self.dreads, member)
        applicant = make_user("applicant")
        add_member(
            self.dreads, applicant, status=TribeGroupMembership.STATUS_PENDING
        )
        outsider = make_user("outsider")

        self.assertEqual(visible_group_ids(member), {self.dreads.pk})
        self.assertEqual(visible_group_ids(applicant), frozenset())
        self.assertEqual(visible_group_ids(outsider), frozenset())
        self.assertFalse(user_can_manage_group(member, self.dreads))

    def test_a_chief_in_any_region_seat_sees_and_manages_only_that_group(
        self,
    ):
        for region in ("US", "EU", "AU"):
            chief = make_user(f"chief_{region}")
            TribeGroupChief.objects.create(
                tribe_group=self.carriers, region=region, user=chief
            )
            with self.subTest(region=region):
                self.assertEqual(visible_group_ids(chief), {self.carriers.pk})
                self.assertTrue(user_can_manage_group(chief, self.carriers))
                self.assertFalse(user_can_manage_group(chief, self.dreads))

    def test_a_tribe_chief_sees_every_group_of_their_tribe_only(self):
        self.assertEqual(
            visible_group_ids(self.supply_chief), {self.mining.pk}
        )
        self.assertTrue(user_can_manage_group(self.supply_chief, self.mining))
        self.assertFalse(user_can_manage_group(self.supply_chief, self.dreads))

    def _executor(self):
        user = make_user("executor")
        EveCharacter.objects.create(
            character_id=EXECUTOR_CHARACTER_ID,
            character_name="Executor",
            user=user,
        )
        return user

    def test_the_executor_runs_a_chiefless_tribe_but_not_one_with_a_chief(
        self,
    ):
        executor = self._executor()

        self.assertEqual(
            visible_group_ids(executor),
            {self.dreads.pk, self.carriers.pk, *self.seeded},
        )
        self.assertTrue(user_can_manage_group(executor, self.dreads))
        self.assertFalse(user_can_manage_group(executor, self.mining))

    def test_the_executor_still_leads_a_chiefless_tribe_group_with_a_seat(
        self,
    ):
        """Interim chief is tribe-level (docs/tribes/interim-chiefs.md): a
        chief seat on one group does not take the tribe from the executor."""
        TribeGroupChief.objects.create(
            tribe_group=self.dreads, region="EU", user=make_user("seat")
        )
        executor = self._executor()

        self.assertEqual(
            visible_group_ids(executor),
            {self.dreads.pk, self.carriers.pk, *self.seeded},
        )
        self.assertTrue(user_can_manage_group(executor, self.dreads))

    def test_answers_do_not_leak_between_users_or_calls(self):
        chief = make_user("dreads_chief")
        TribeGroupChief.objects.create(
            tribe_group=self.dreads, region="US", user=chief
        )
        member = make_user("carrier_member")
        add_member(self.carriers, member)

        for _ in range(2):
            self.assertEqual(visible_group_ids(chief), {self.dreads.pk})
            self.assertEqual(visible_group_ids(member), {self.carriers.pk})
            self.assertFalse(user_can_manage_group(member, self.dreads))
            self.assertTrue(user_can_manage_group(chief, self.dreads))
        # A batch for one user does not answer for another.
        with feature_batch(chief):
            self.assertEqual(visible_group_ids(chief), {self.dreads.pk})
        self.assertEqual(visible_group_ids(member), {self.carriers.pk})

    def test_a_seat_given_or_taken_shows_on_the_next_call(self):
        user = make_user("seat_changer")
        self.assertEqual(visible_group_ids(user), frozenset())
        seat = TribeGroupChief.objects.create(
            tribe_group=self.dreads, region="US", user=user
        )
        self.assertEqual(visible_group_ids(user), {self.dreads.pk})
        seat.delete()
        self.assertEqual(visible_group_ids(user), frozenset())

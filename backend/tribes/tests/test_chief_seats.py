"""A tribe group's timezone chief seats (US, EU).

Every seated chief leads the group: they manage it, use tribe-chief
features (freight.manage, #3113), and get the group's pings. Pilots
volunteer for one seat; the executor appoints into that seat; superusers
fill or empty any seat.
"""

import importlib
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission, User
from django.db.models import signals as django_signals
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from app.testing import make_token
from eveonline.models import EveCharacter, EvePlayer
from groups.helpers import (
    TRIBE_CHIEF_GROUP_NAME,
    sync_tribe_chief_group_membership,
)
from groups.helpers.feature_access import can_use_feature, clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncFeatures,
)
from groups.models import PilotFeature
from timezones.models import PilotTimezone
from tribes.helpers import user_can_manage_group
from tribes.helpers.chief_regions import home_region, pick_region
from tribes.helpers.chiefs import (
    ChiefResolver,
    ChiefVolunteerError,
    appoint,
    set_chief,
    volunteer,
)
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)

EXECUTOR_CHARACTER_ID = 634915984


def setUpModule():
    # pylint: disable-next=import-outside-toplevel
    from discord.signals import (  # noqa: PLC0415
        group_post_save,
        user_group_changed,
    )

    django_signals.m2m_changed.disconnect(
        user_group_changed,
        sender=User.groups.through,
        dispatch_uid="user_group_changed",
    )
    django_signals.post_save.disconnect(
        group_post_save, sender=Group, dispatch_uid="group_post_save"
    )


def _veteran(user, *groups, days=40):
    """An active member of each group for ``days`` (chiefs need 30)."""
    since = timezone.now() - timedelta(days=days)
    for group in groups:
        TribeGroupMembership.objects.create(
            user=user,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
            approved_at=since,
        )


def _pilot(username, character_id, home=None):
    user = User.objects.create_user(username=username)
    # Volunteering takes the same right as applying (tribes.apply).
    user.user_permissions.add(
        Permission.objects.get(
            codename="add_tribegroupmembership",
            content_type__app_label="tribes",
        )
    )
    character = EveCharacter.objects.create(
        character_id=character_id, character_name=username.title(), user=user
    )
    EvePlayer.objects.create(
        user=user, primary_character=character, nickname=username
    )
    if home:
        PilotTimezone.objects.create(
            user=user,
            home=home,
            assessed_at=timezone.now(),
            changed_at=timezone.now(),
        )
    return user


class ChiefRegionTests(TestCase):
    def test_home_region_reads_home_then_brackets(self):
        self.assertEqual(home_region("EU", ["USTZ"]), "EU")
        self.assertEqual(home_region(None, ["AUTZ+", "EUTZ"]), "EU")
        self.assertIsNone(home_region("AU", ["AUTZ"]))
        self.assertIsNone(home_region("", []))

    def test_pick_region_prefers_free_own_seat(self):
        self.assertEqual(pick_region("EU", set()), "EU")
        self.assertEqual(pick_region("EU", {"EU"}), "US")
        self.assertEqual(pick_region(None, {"US"}), "EU")
        self.assertIsNone(pick_region("AU", {"US", "EU"}))


@override_settings(ALLIANCE_EXECUTOR_CHARACTER_ID=EXECUTOR_CHARACTER_ID)
class ChiefSeatTests(TestCase):
    def setUp(self):
        # Feature grants are cached in the process: another test's snapshot
        # must not grant anything here.
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        notify = patch("tribes.helpers.chiefs.notify_user")
        self.notify = notify.start()
        self.addCleanup(notify.stop)
        dm = patch("tribes.helpers.chiefs._queue_dm_update")
        dm.start()
        self.addCleanup(dm.stop)

        self.executor = _pilot("bear", EXECUTOR_CHARACTER_ID)
        self.us_chief = _pilot("usa", 93001, home="US")
        self.eu_chief = _pilot("euro", 93002, home="EU")
        self.au_pilot = _pilot("aussie", 93003, home="AU")
        self.eu_pilot = _pilot("berlin", 93004, home="EU")
        self.member = _pilot("member", 93005)
        self.superuser = User.objects.create_superuser(username="root")
        self.tribe = Tribe.objects.create(name="Supply", slug="supply-seats")
        self.group = TribeGroup.objects.create(
            tribe=self.tribe, name="Freighters", code="supply.seats"
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.us_chief
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="EU", user=self.eu_chief
        )
        for pilot in (
            self.us_chief,
            self.eu_chief,
            self.au_pilot,
            self.eu_pilot,
        ):
            _veteran(pilot, self.group)

    def _regions(self):
        return dict(
            TribeGroupChief.objects.filter(tribe_group=self.group).values_list(
                "region", "user_id"
            )
        )

    def test_every_seated_chief_manages_the_group(self):
        self.assertTrue(user_can_manage_group(self.us_chief, self.group))
        self.assertTrue(user_can_manage_group(self.eu_chief, self.group))
        self.assertFalse(user_can_manage_group(self.member, self.group))

    def test_every_seated_chief_gets_freight_manage(self):
        SyncFeatures().handle()
        feature = PilotFeature.objects.get(code="freight.manage")
        feature.tribe_groups.set([self.group])
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)

        self.assertTrue(can_use_feature(self.us_chief, "freight.manage"))
        self.assertTrue(can_use_feature(self.eu_chief, "freight.manage"))
        self.assertFalse(can_use_feature(self.member, "freight.manage"))

    def test_resolver_lists_every_chief_in_seat_order(self):
        acting = ChiefResolver().for_group(self.group)
        self.assertFalse(acting.is_interim)
        self.assertEqual(acting.user, self.us_chief)
        self.assertEqual(acting.users, (self.us_chief, self.eu_chief))

    def test_group_with_no_seats_is_led_by_the_tribe_chief(self):
        self.tribe.chief = self.member
        self.tribe.save()
        TribeGroupChief.objects.filter(tribe_group=self.group).delete()
        acting = ChiefResolver().for_group(self.group)
        self.assertTrue(acting.is_interim)
        self.assertEqual(acting.users, (self.member,))

    def test_tribe_chief_group_includes_every_seat(self):
        sync_tribe_chief_group_membership()
        chiefs = set(
            Group.objects.get(
                name=TRIBE_CHIEF_GROUP_NAME
            ).user_set.values_list("pk", flat=True)
        )
        self.assertTrue({self.us_chief.pk, self.eu_chief.pk} <= chiefs)

    def test_application_notifies_every_chief(self):
        # The package re-exports a function named like the module.
        module = importlib.import_module(
            "tribes.endpoints.memberships.post_membership"
        )
        membership = self.group.memberships.create(user=self.member)
        with patch.object(module, "notify_user") as notify:
            # pylint: disable-next=protected-access
            module._notify_chief_of_new_request(membership)
        notified = {call.args[0] for call in notify.call_args_list}
        self.assertEqual(notified, {self.us_chief, self.eu_chief})

    def test_volunteer_takes_their_own_open_seat(self):
        TribeGroupChief.objects.filter(region="EU").delete()
        offer = volunteer(self.eu_pilot, self.tribe, self.group)
        self.assertEqual(offer.region, "EU")

    def test_volunteer_falls_back_to_a_free_seat(self):
        TribeGroupChief.objects.filter(region="US").delete()
        offer = volunteer(self.eu_pilot, self.tribe, self.group)
        self.assertEqual(offer.region, "US")

    def test_an_au_pilot_volunteers_for_a_free_seat(self):
        TribeGroupChief.objects.filter(region="EU").delete()
        offer = volunteer(self.au_pilot, self.tribe, self.group)
        self.assertEqual(offer.region, "EU")

    def test_there_is_no_au_seat_to_volunteer_for(self):
        TribeGroupChief.objects.filter(region="EU").delete()
        with self.assertRaises(ChiefVolunteerError):
            volunteer(self.au_pilot, self.tribe, self.group, region="AU")

    def test_volunteer_cannot_pick_a_filled_seat(self):
        with self.assertRaises(ChiefVolunteerError):
            volunteer(self.au_pilot, self.tribe, self.group, region="EU")

    def test_a_chief_cannot_volunteer_for_another_seat(self):
        TribeGroupChief.objects.filter(region="EU").delete()
        with self.assertRaises(ChiefVolunteerError):
            volunteer(self.us_chief, self.tribe, self.group, region="EU")

    def test_full_group_takes_no_volunteers(self):
        with self.assertRaises(ChiefVolunteerError):
            volunteer(self.au_pilot, self.tribe, self.group)

    def test_appoint_fills_the_offers_seat_and_keeps_the_others(self):
        TribeGroupChief.objects.filter(tribe_group=self.group).delete()
        us_offer = volunteer(self.au_pilot, self.tribe, self.group)
        eu_offer = volunteer(self.eu_pilot, self.tribe, self.group)
        self.assertEqual((us_offer.region, eu_offer.region), ("US", "EU"))

        appoint(us_offer, self.executor)

        self.assertEqual(self._regions(), {"US": self.au_pilot.pk})
        eu_offer.refresh_from_db()
        self.assertEqual(eu_offer.status, TribeChiefVolunteer.STATUS_PENDING)
        self.assertTrue(
            self.group.memberships.filter(
                user=self.au_pilot, status="active"
            ).exists()
        )

    def test_appoint_places_an_offer_without_a_seat_in_a_free_one(self):
        TribeGroupChief.objects.filter(region="EU").delete()
        offer = TribeChiefVolunteer.objects.create(
            tribe=self.tribe, tribe_group=self.group, user=self.au_pilot
        )
        appoint(offer, self.executor)
        self.assertEqual(self._regions()["EU"], self.au_pilot.pk)

    def test_appoint_refuses_an_offer_without_a_seat_when_both_are_full(self):
        offer = TribeChiefVolunteer.objects.create(
            tribe=self.tribe, tribe_group=self.group, user=self.au_pilot
        )
        with self.assertRaises(ChiefVolunteerError):
            appoint(offer, self.executor)

    def test_a_leftover_au_chief_does_not_manage_the_group(self):
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="AU", user=self.au_pilot
        )
        self.assertFalse(user_can_manage_group(self.au_pilot, self.group))

    def test_superuser_fills_a_seat_by_region(self):
        set_chief(
            self.superuser, self.tribe, self.group, self.au_pilot, region="EU"
        )
        self.assertEqual(self._regions()["EU"], self.au_pilot.pk)

    def test_superuser_cannot_fill_an_au_seat(self):
        with self.assertRaises(ChiefVolunteerError):
            set_chief(
                self.superuser,
                self.tribe,
                self.group,
                self.au_pilot,
                region="AU",
            )
        self.assertNotIn(self.au_pilot.pk, self._regions().values())

    def test_superuser_moves_a_chief_to_another_seat(self):
        TribeGroupChief.objects.filter(region="US").delete()
        set_chief(
            self.superuser, self.tribe, self.group, self.eu_chief, region="US"
        )
        self.assertEqual(self._regions(), {"US": self.eu_chief.pk})

    def test_superuser_empties_one_seat(self):
        set_chief(self.superuser, self.tribe, self.group, None, region="US")
        self.assertEqual(self._regions(), {"EU": self.eu_chief.pk})

    def test_emptying_a_group_seat_needs_a_region(self):
        with self.assertRaises(ChiefVolunteerError):
            set_chief(self.superuser, self.tribe, self.group, None)


@override_settings(ALLIANCE_EXECUTOR_CHARACTER_ID=EXECUTOR_CHARACTER_ID)
class ChiefSeatApiTests(TestCase):
    def setUp(self):
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.client = Client()
        self.us_chief = _pilot("usa", 94001, home="US")
        self.eu_chief = _pilot("euro", 94002, home="EU")
        self.superuser = User.objects.create_superuser(username="root")
        self.tribe = Tribe.objects.create(name="Capitals", slug="cap-seats")
        self.group = TribeGroup.objects.create(
            tribe=self.tribe, name="Dreads", code="capitals.seat-dreads"
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.us_chief
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="EU", user=self.eu_chief
        )

    def test_group_lists_the_us_and_eu_seats(self):
        response = self.client.get(
            f"/api/tribes/{self.tribe.pk}/groups/{self.group.pk}"
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["chief"]["character_id"], 94001)
        self.assertFalse(body["chief_is_interim"])
        seats = {seat["region"]: seat for seat in body["chiefs"]}
        self.assertEqual(list(seats), ["US", "EU"])
        self.assertEqual(seats["EU"]["chief"]["character_id"], 94002)
        self.assertEqual(seats["EU"]["label"], "EUTZ")
        self.assertFalse(seats["EU"]["is_open"])

    def test_a_leftover_au_seat_is_left_out(self):
        # Old code can write one between the migration and the rollout.
        TribeGroupChief.objects.create(
            tribe_group=self.group,
            region="AU",
            user=_pilot("aussie", 94004),
        )
        response = self.client.get(
            f"/api/tribes/{self.tribe.pk}/groups/{self.group.pk}"
        )
        self.assertEqual(response.status_code, 200)
        regions = [seat["region"] for seat in response.json()["chiefs"]]
        self.assertEqual(regions, ["US", "EU"])

    def test_superuser_sets_a_seat_over_the_api(self):
        pilot = _pilot("berlin", 94003)
        response = self.client.put(
            f"/api/tribes/{self.tribe.pk}/groups/{self.group.pk}/chief",
            data={"user_id": pilot.pk, "region": "EU"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.superuser)}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["region"], "EU")
        self.assertTrue(
            TribeGroupChief.objects.filter(
                tribe_group=self.group, region="EU", user=pilot
            ).exists()
        )

"""A tribe group's chiefs: any number, each with their own timezones.

Every chief leads the group: they manage it, use tribe-chief features
(freight.manage, #3113), and get the group's pings. The group's target is how
many it wants: while it has fewer, seats show as open and take volunteers.
"""

import importlib
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission, User
from django.db import connection
from django.db.models import signals as django_signals
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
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
from tribes.helpers.chiefs import (
    ChiefResolver,
    ChiefVolunteerError,
    appoint,
    set_chief,
    set_chief_target,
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


def _pilot(username, character_id, home=None, brackets=None):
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
            brackets=brackets or [f"{home}TZ"],
            assessed_at=timezone.now(),
            changed_at=timezone.now(),
        )
    return user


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
            tribe_group=self.group, user=self.us_chief
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, user=self.eu_chief
        )
        for pilot in (
            self.us_chief,
            self.eu_chief,
            self.au_pilot,
            self.eu_pilot,
        ):
            _veteran(pilot, self.group)

    def _chiefs(self):
        return list(
            TribeGroupChief.objects.filter(tribe_group=self.group).values_list(
                "user_id", flat=True
            )
        )

    def _target(self, target):
        self.group.chief_target = target
        self.group.save()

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

    def test_volunteer_when_the_group_wants_more_chiefs(self):
        self._target(3)
        offer = volunteer(self.au_pilot, self.tribe, self.group)
        self.assertEqual(offer.status, TribeChiefVolunteer.STATUS_PENDING)

    def test_a_group_at_its_target_takes_no_volunteers(self):
        with self.assertRaises(ChiefVolunteerError):
            volunteer(self.au_pilot, self.tribe, self.group)

    def test_a_chief_cannot_volunteer_again(self):
        self._target(3)
        with self.assertRaises(ChiefVolunteerError):
            volunteer(self.us_chief, self.tribe, self.group)

    def test_appoint_keeps_other_offers_until_the_target_is_met(self):
        self._target(4)
        self.member.user_permissions.set(self.au_pilot.user_permissions.all())
        _veteran(self.member, self.group)
        offers = [
            volunteer(pilot, self.tribe, self.group)
            for pilot in (self.au_pilot, self.eu_pilot, self.member)
        ]

        appoint(offers[0], self.executor)
        offers[1].refresh_from_db()
        self.assertEqual(offers[1].status, TribeChiefVolunteer.STATUS_PENDING)

        appoint(offers[1], self.executor)
        offers[2].refresh_from_db()
        self.assertEqual(offers[2].status, TribeChiefVolunteer.STATUS_CLOSED)
        self.assertEqual(
            self._chiefs(),
            [
                self.us_chief.pk,
                self.eu_chief.pk,
                self.au_pilot.pk,
                self.eu_pilot.pk,
            ],
        )

    def test_two_chiefs_can_share_a_timezone(self):
        set_chief(self.superuser, self.tribe, self.group, self.eu_pilot)
        self.assertEqual(
            self._chiefs(),
            [self.us_chief.pk, self.eu_chief.pk, self.eu_pilot.pk],
        )
        self.assertTrue(user_can_manage_group(self.eu_pilot, self.group))

    def test_adding_a_chief_twice_changes_nothing(self):
        set_chief(self.superuser, self.tribe, self.group, self.eu_chief)
        self.assertEqual(len(self._chiefs()), 2)

    def test_swap_replaces_only_the_named_chief(self):
        set_chief(
            self.superuser,
            self.tribe,
            self.group,
            self.au_pilot,
            replaces=self.us_chief,
        )
        self.assertEqual(self._chiefs(), [self.eu_chief.pk, self.au_pilot.pk])

    def test_swap_for_another_chief_is_refused(self):
        with self.assertRaises(ChiefVolunteerError):
            set_chief(
                self.superuser,
                self.tribe,
                self.group,
                self.eu_chief,
                replaces=self.us_chief,
            )
        self.assertEqual(len(self._chiefs()), 2)

    def test_removing_names_the_chief(self):
        with self.assertRaises(ChiefVolunteerError):
            set_chief(self.superuser, self.tribe, self.group, None)
        with self.assertRaises(ChiefVolunteerError):
            set_chief(
                self.superuser,
                self.tribe,
                self.group,
                None,
                replaces=self.member,
            )
        set_chief(
            self.superuser,
            self.tribe,
            self.group,
            None,
            replaces=self.us_chief,
        )
        self.assertEqual(self._chiefs(), [self.eu_chief.pk])

    def test_lowering_the_target_closes_offers_and_keeps_chiefs(self):
        self._target(3)
        offer = volunteer(self.au_pilot, self.tribe, self.group)
        set_chief_target(self.superuser, self.group, 1)
        offer.refresh_from_db()
        self.assertEqual(offer.status, TribeChiefVolunteer.STATUS_CLOSED)
        self.assertEqual(len(self._chiefs()), 2)

    def test_target_change_that_leaves_a_seat_open_keeps_offers(self):
        self._target(5)
        offer = volunteer(self.au_pilot, self.tribe, self.group)
        set_chief_target(self.superuser, self.group, 3)
        offer.refresh_from_db()
        self.assertEqual(offer.status, TribeChiefVolunteer.STATUS_PENDING)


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
            tribe_group=self.group, user=self.us_chief
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, user=self.eu_chief
        )

    def _get(self, user=None):
        headers = (
            {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}
            if user
            else {}
        )
        response = self.client.get(
            f"/api/tribes/{self.tribe.pk}/groups/{self.group.pk}", **headers
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def _put(self, path, user, **data):
        return self.client.put(
            f"/api/tribes/{self.tribe.pk}/groups/{self.group.pk}/{path}",
            data=data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def test_each_chief_shows_their_own_timezones(self):
        TribeGroupChief.objects.create(
            tribe_group=self.group,
            user=_pilot(
                "aussie", 94005, home="AU", brackets=["EUTZ", "AUTZ", "AUTZ+"]
            ),
        )
        TribeGroupChief.objects.create(
            tribe_group=self.group, user=_pilot("unknown", 94006)
        )
        body = self._get()
        self.assertEqual(body["chief"]["character_id"], 94001)
        self.assertFalse(body["chief_is_interim"])
        self.assertEqual(
            [
                (
                    seat["chief"]["character_id"],
                    seat["label"],
                    seat["timezones"],
                )
                for seat in body["chiefs"]
            ],
            [
                (94001, "USTZ", ["USTZ"]),
                (94002, "EUTZ", ["EUTZ"]),
                (94005, "AUTZ", ["AUTZ", "EUTZ"]),
                (94006, "", []),
            ],
        )

    def test_the_target_sets_how_many_seats_are_open(self):
        for target, open_seats in ((0, 0), (1, 0), (2, 0), (5, 3)):
            with self.subTest(target=target):
                response = self._put(
                    "chief-target", self.superuser, chief_target=target
                )
                self.assertEqual(response.status_code, 200, response.content)
                body = self._get()
                self.assertEqual(body["chief_target"], target)
                self.assertEqual(
                    [seat["is_open"] for seat in body["chiefs"]],
                    [False, False] + [True] * open_seats,
                )

    def test_who_sets_the_target(self):
        tribe_chief = _pilot("casper", 94007)
        self.tribe.chief = tribe_chief
        self.tribe.save()
        for user, status in ((self.us_chief, 403), (tribe_chief, 200)):
            with self.subTest(user=user.username):
                response = self._put("chief-target", user, chief_target=4)
                self.assertEqual(response.status_code, status)
        for bad in (-1, 21):
            with self.subTest(target=bad):
                response = self._put(
                    "chief-target", tribe_chief, chief_target=bad
                )
                self.assertEqual(response.status_code, 400)
        self.group.refresh_from_db()
        self.assertEqual(self.group.chief_target, 4)

    def test_a_hidden_roster_hides_chiefs_names_and_timezones(self):
        self.group.roster_hidden = True
        self.group.save()
        for seat in self._get()["chiefs"]:
            self.assertIsNone(seat["chief"])
            self.assertIsNone(seat["user_id"])
            self.assertEqual((seat["label"], seat["timezones"]), ("", []))

    def test_superuser_adds_swaps_and_removes_over_the_api(self):
        pilot = _pilot("berlin", 94003)
        response = self._put("chief", self.superuser, user_id=pilot.pk)
        self.assertEqual(response.status_code, 200, response.content)
        other = _pilot("second", 94004)
        response = self._put(
            "chief",
            self.superuser,
            user_id=other.pk,
            replaces_user_id=pilot.pk,
        )
        self.assertEqual(response.status_code, 200, response.content)
        response = self._put(
            "chief", self.superuser, replaces_user_id=self.us_chief.pk
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            list(
                TribeGroupChief.objects.filter(
                    tribe_group=self.group
                ).values_list("user_id", flat=True)
            ),
            [self.eu_chief.pk, other.pk],
        )

    def test_list_queries_do_not_grow_with_chiefs(self):
        url = f"/api/tribes/{self.tribe.pk}/groups"
        self.client.get(url)
        with CaptureQueriesContext(connection) as few:
            self.client.get(url)
        for i in range(3):
            TribeGroupChief.objects.create(
                tribe_group=self.group,
                user=_pilot(f"extra{i}", 95000 + i, home="EU"),
            )
        with CaptureQueriesContext(connection) as many:
            body = self.client.get(url).json()
        self.assertEqual(len(body[0]["chiefs"]), 5)
        self.assertEqual(len(few), len(many))

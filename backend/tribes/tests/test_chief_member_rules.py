"""Chief seats on the Members tab: who may volunteer, who seats directly.

A group seat takes offers only from members of 30 days or more; the tribe
chief (and structure managers) seat any member directly; a volunteer can
withdraw a waiting offer.
"""

import json
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.utils import timezone

from tribes.helpers.chiefs import (
    CHIEF_MIN_MEMBER_DAYS,
    answered_dm,
    volunteer_from,
)
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)
from tribes.tests.test_chief_volunteers import (  # noqa: F401  # pylint: disable=unused-import
    EXECUTOR_CHARACTER_ID,
    _auth,
    _pilot,
    _veteran,
    setUpModule,
)

BASE_URL = "/api/tribes"


@override_settings(ALLIANCE_EXECUTOR_CHARACTER_ID=EXECUTOR_CHARACTER_ID)
class ChiefMemberRulesTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        for target in (
            "tribes.tasks.discord",
            "tribes.helpers.chiefs.notify_user",
        ):
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.dm = patch("tribes.helpers.chiefs._queue_dm_update").start()
        self.addCleanup(patch.stopall)
        self.executor = _pilot(
            "bear", EXECUTOR_CHARACTER_ID, "BearThatCares", 700
        )
        self.casper = _pilot("casper", 92001, "Casper Sullivan", 701)
        self.veteran = _pilot("rhea", 92002, "Rhea Tovanas", 702)
        self.newcomer = _pilot("kade", 92003, "Kade Ostrin", 703)
        self.outsider = _pilot("zigg", 92004, "Zigg Omelo", 704)
        self.capitals = Tribe.objects.create(
            name="Capitals", slug="capitals-rules", chief=self.casper
        )
        self.dreads = TribeGroup.objects.create(
            tribe=self.capitals, name="Dreads", code="capitals.dreads-rules"
        )
        self.other_tribe = Tribe.objects.create(
            name="Supply", slug="supply-rules"
        )
        self.freighters = TribeGroup.objects.create(
            tribe=self.other_tribe, name="Freighters", code="supply.frt-rules"
        )
        _veteran(self.veteran, self.dreads)
        _veteran(self.newcomer, self.dreads, days=7)

    def _group(self, user=None, group=None):
        group = group or self.dreads
        kwargs = _auth(user) if user else {}
        return self.client.get(
            f"{BASE_URL}/{group.tribe_id}/groups/{group.pk}", **kwargs
        ).json()

    def _volunteer(self, user):
        return self.client.post(
            f"{BASE_URL}/{self.capitals.pk}/chief-volunteers",
            data={"tribe_group_id": self.dreads.pk},
            content_type="application/json",
            **_auth(user),
        )

    def _seat(self, by, who, group=None, replaces=None):
        group = group or self.dreads
        return self.client.put(
            f"{BASE_URL}/{group.tribe_id}/groups/{group.pk}/chief",
            data=json.dumps(
                {
                    "user_id": who.pk if who else None,
                    "replaces_user_id": replaces.pk if replaces else None,
                }
            ),
            content_type="application/json",
            **_auth(by),
        )

    def _target(self, target):
        TribeGroup.objects.filter(pk=self.dreads.pk).update(
            chief_target=target
        )

    # Who may volunteer

    def test_member_of_30_days_volunteers(self):
        body = self._group(self.veteran)
        self.assertTrue(body["can_volunteer_chief"])
        self.assertIsNone(body["chief_volunteer_from"])
        response = self._volunteer(self.veteran)
        self.assertEqual(response.status_code, 201, response.content)
        body = self._group(self.veteran)
        self.assertFalse(body["can_volunteer_chief"])
        self.assertEqual(
            body["chief_offer_id"], TribeChiefVolunteer.objects.get().pk
        )

    def test_member_under_30_days_is_told_when(self):
        body = self._group(self.newcomer)
        self.assertFalse(body["can_volunteer_chief"])
        expected = volunteer_from(self.newcomer, self.dreads)
        self.assertEqual(body["chief_volunteer_from"], expected.isoformat())
        response = self._volunteer(self.newcomer)
        self.assertEqual(response.status_code, 403)
        self.assertIn(
            f"{CHIEF_MIN_MEMBER_DAYS} days in Dreads",
            response.json()["detail"],
        )
        self.assertFalse(TribeChiefVolunteer.objects.exists())

    def test_day_30_opens_the_seat(self):
        TribeGroupMembership.objects.filter(user=self.newcomer).update(
            approved_at=timezone.now()
            - timedelta(days=CHIEF_MIN_MEMBER_DAYS, minutes=1)
        )
        self.assertTrue(self._group(self.newcomer)["can_volunteer_chief"])
        self.assertEqual(self._volunteer(self.newcomer).status_code, 201)

    def test_rejoining_restarts_the_clock(self):
        TribeGroupMembership.objects.filter(user=self.veteran).update(
            status=TribeGroupMembership.STATUS_INACTIVE
        )
        self.assertIsNone(volunteer_from(self.veteran, self.dreads))
        self.assertEqual(self._volunteer(self.veteran).status_code, 403)

    def test_non_member_cannot_volunteer_and_gets_no_date(self):
        body = self._group(self.outsider)
        self.assertFalse(body["can_volunteer_chief"])
        self.assertIsNone(body["chief_volunteer_from"])
        response = self._volunteer(self.outsider)
        self.assertEqual(response.status_code, 403)
        self.assertIn("Only members of Dreads", response.json()["detail"])

    def test_anonymous_gets_no_chief_flags(self):
        body = self._group()
        self.assertFalse(body["can_volunteer_chief"])
        self.assertFalse(body["can_seat_chief"])
        self.assertIsNone(body["chief_offer_id"])
        self.assertEqual(
            [seat["offer_count"] for seat in body["chiefs"]], [0, 0]
        )

    # The tribe chief seats a member directly

    def test_tribe_chief_seats_a_new_member(self):
        self._volunteer(self.veteran)
        body = self._group(self.casper)
        self.assertTrue(body["can_seat_chief"])
        self.assertEqual(
            [seat["offer_count"] for seat in body["chiefs"]], [1, 0]
        )
        self.assertEqual(
            [
                seat["offer_count"]
                for seat in self._group(self.veteran)["chiefs"]
            ],
            [0, 0],
        )

        self._target(1)
        response = self._seat(self.casper, self.newcomer)
        self.assertEqual(response.status_code, 200, response.content)
        seat = TribeGroupChief.objects.get(tribe_group=self.dreads)
        self.assertEqual(seat.user, self.newcomer)
        # The last open seat is filled: the waiting offer is closed.
        self.assertEqual(
            TribeChiefVolunteer.objects.get().status,
            TribeChiefVolunteer.STATUS_CLOSED,
        )

    def test_tribe_chief_seats_members_only(self):
        response = self._seat(self.casper, self.outsider)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(TribeGroupChief.objects.exists())

    def test_tribe_chief_only_in_their_own_tribe(self):
        _veteran(self.veteran, self.freighters)
        response = self._seat(self.casper, self.veteran, group=self.freighters)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            self._group(self.casper, self.freighters)["can_seat_chief"]
        )
        tribe_seat = self.client.put(
            f"{BASE_URL}/{self.capitals.pk}/chief",
            data=json.dumps({"user_id": self.veteran.pk}),
            content_type="application/json",
            **_auth(self.casper),
        )
        self.assertEqual(tribe_seat.status_code, 403)

    def test_plain_member_cannot_seat(self):
        self.assertFalse(self._group(self.veteran)["can_seat_chief"])
        response = self._seat(self.veteran, self.veteran)
        self.assertEqual(response.status_code, 403)

    def test_member_search_for_the_tribe_chief(self):
        url = f"{BASE_URL}/chief-candidates"
        response = self.client.get(
            url,
            {"q": "o", "tribe_group_id": self.dreads.pk},
            **_auth(self.casper),
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.get(
            url,
            {"q": "Ka", "tribe_group_id": self.dreads.pk},
            **_auth(self.casper),
        )
        self.assertEqual(
            [row["character_name"] for row in response.json()],
            ["Kade Ostrin"],
        )
        # Pilots outside the group aren't offered.
        response = self.client.get(
            url,
            {"q": "Zigg", "tribe_group_id": self.dreads.pk},
            **_auth(self.casper),
        )
        self.assertEqual(response.json(), [])
        # Without a group the search stays for structure managers.
        self.assertEqual(
            self.client.get(
                url, {"q": "Ka"}, **_auth(self.casper)
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                url,
                {"q": "Ka", "tribe_group_id": self.dreads.pk},
                **_auth(self.veteran),
            ).status_code,
            403,
        )

    # Withdrawing an offer

    def _withdraw(self, user, offer):
        return self.client.post(
            f"{BASE_URL}/chief-volunteers/{offer.pk}/withdraw",
            **_auth(user),
        )

    def test_volunteer_withdraws(self):
        self._volunteer(self.veteran)
        offer = TribeChiefVolunteer.objects.get()
        response = self._withdraw(self.veteran, offer)
        self.assertEqual(response.status_code, 200, response.content)
        offer.refresh_from_db()
        self.assertEqual(offer.status, TribeChiefVolunteer.STATUS_CLOSED)
        self.assertEqual(offer.decided_by, self.veteran)
        self.assertTrue(self.dm.called)
        self.assertTrue(answered_dm(offer)["title"].startswith("Withdrawn:"))
        body = self._group(self.veteran)
        self.assertIsNone(body["chief_offer_id"])
        self.assertTrue(body["can_volunteer_chief"])
        # Once answered it can't be withdrawn again.
        self.assertEqual(self._withdraw(self.veteran, offer).status_code, 400)

    def test_only_the_volunteer_withdraws(self):
        self._volunteer(self.veteran)
        offer = TribeChiefVolunteer.objects.get()
        self.assertEqual(self._withdraw(self.executor, offer).status_code, 403)
        offer.refresh_from_db()
        self.assertEqual(offer.status, TribeChiefVolunteer.STATUS_PENDING)

    def test_closed_by_appointment_is_not_a_withdrawal(self):
        self._volunteer(self.veteran)
        offer = TribeChiefVolunteer.objects.get()
        self._target(1)
        self._seat(self.casper, self.newcomer)
        offer.refresh_from_db()
        self.assertEqual(offer.status, TribeChiefVolunteer.STATUS_CLOSED)
        self.assertIn(
            "isn't looking for a chief now", answered_dm(offer)["title"]
        )

    def test_seating_over_your_own_offer_is_not_a_withdrawal(self):
        _veteran(self.casper, self.dreads)
        self._volunteer(self.casper)
        offer = TribeChiefVolunteer.objects.get()
        response = self._seat(self.casper, self.casper)
        self.assertEqual(response.status_code, 200, response.content)
        offer.refresh_from_db()
        self.assertEqual(offer.status, TribeChiefVolunteer.STATUS_CLOSED)
        self.assertIn(
            "isn't looking for a chief now", answered_dm(offer)["title"]
        )

    def test_tribe_chief_empties_a_group_seat(self):
        self._seat(self.casper, self.newcomer)
        response = self._seat(self.casper, None, replaces=self.newcomer)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(TribeGroupChief.objects.exists())

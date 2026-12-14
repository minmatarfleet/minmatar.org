from datetime import date, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

import requests

from eveonline.client import EsiResponse
from intel.capitals import activity, affiliation, history, zkill
from intel.models import CapitalPilot, CapitalTarget

TODAY = date(2026, 12, 10)


class Response:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class FetchTests(TestCase):
    @patch.object(zkill.time, "sleep")
    @patch.object(zkill, "zkill_get")
    def test_an_error_body_is_a_failure_not_an_empty_month(self, get, _):
        get.return_value = Response({"error": "throttled"})
        with self.assertRaises(zkill.ZkillRejected):
            zkill.fetch_mails("kills/allianceID/1")

    @patch.object(zkill.time, "sleep")
    @patch.object(zkill, "zkill_get")
    def test_a_listing_without_killmail_bodies_is_a_failure(self, get, _):
        get.return_value = Response(
            [{"killmail_id": 1, "zkb": {"hash": "abc"}}]
        )
        with self.assertRaises(zkill.ZkillRejected):
            zkill.fetch_mails("kills/characterID/1/groupID/485")

    @patch.object(zkill.time, "sleep")
    @patch.object(zkill, "zkill_get")
    def test_a_throttle_is_not_an_ordinary_failure(self, get, _):
        for code in (403, 429):
            answer = requests.Response()
            answer.status_code = code
            get.return_value = answer
            with self.assertRaises(zkill.ZkillThrottled):
                zkill.fetch_mails("kills/allianceID/1")

    @patch.object(zkill.time, "sleep")
    @patch.object(zkill, "zkill_get")
    def test_reads_pages_until_a_short_one(self, get, _):
        get.side_effect = [
            Response([{"victim": {}}] * 200),
            Response([{"victim": {}}]),
        ]
        self.assertEqual(len(zkill.fetch_mails("kills/allianceID/1")), 201)


class HistoryTests(TestCase):
    def setUp(self):
        self.target = CapitalTarget.objects.create(
            alliance_id=1, name="Foes", founded_on=date(2026, 11, 3)
        )

    @patch.object(history, "record_mails")
    @patch.object(history, "fetch_mails", return_value=[])
    def test_walks_months_newest_first_to_the_founding(self, fetch, _):
        self.assertTrue(history.read_history_step(self.target, today=TODAY))
        self.assertEqual(self.target.history_cursor, date(2026, 12, 1))
        self.assertEqual(fetch.call_count, 12)  # 6 groups, kills and losses
        history.read_history_step(self.target, today=TODAY)
        self.assertTrue(self.target.history_complete)
        self.assertFalse(history.read_history_step(self.target, today=TODAY))

    @patch.object(history, "record_mails")
    @patch.object(history, "fetch_mails", side_effect=zkill.ZkillUnavailable)
    def test_a_failed_month_does_not_move_the_cursor(self, *_):
        with self.assertRaises(zkill.ZkillUnavailable):
            history.read_history_step(self.target, today=TODAY)
        self.target.refresh_from_db()
        self.assertIsNone(self.target.history_cursor)


class ActivityTests(TestCase):
    def test_latest_active_month_and_lost_capital_groups(self):
        pilot = CapitalPilot.objects.create(character_id=7)
        stats = {
            "months": {
                "202605": {"year": 2026, "month": 5, "shipsDestroyed": 3},
                "202608": {"year": 2026, "month": 8, "shipsLost": 1},
                "202612": {"year": 2026, "month": 12},
            },
            "groups": {
                "30": {"shipsLost": 1},
                "659": {"shipsDestroyed": 3},
                "587": {"shipsLost": 9},
            },
        }
        with patch.object(activity, "fetch", return_value=stats):
            activity.read_activity(pilot)
        pilot.refresh_from_db()
        self.assertEqual(pilot.activity_month, date(2026, 8, 1))
        self.assertEqual(pilot.lost_groups, [30])
        self.assertIsNotNone(pilot.activity_checked_at)


class AffiliationTests(TestCase):
    def setUp(self):
        patcher = patch.object(
            affiliation,
            "names_for",
            return_value={9: "Corp Nine", 500: "Alliance Five"},
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_job_names_the_corporation_and_alliance(self):
        CapitalPilot.objects.create(character_id=1)
        found = {1: {"alliance_id": 500, "corporation_id": 9}}
        with patch.object(affiliation, "_lookup", return_value=found):
            with patch.object(affiliation, "esi_names", return_value={}):
                affiliation.refresh_affiliations()
        pilot = CapitalPilot.objects.get(character_id=1)
        self.assertEqual(pilot.corporation_name, "Corp Nine")
        self.assertEqual(pilot.alliance_name, "Alliance Five")

    def test_a_refused_id_is_not_asked_for_its_name(self):
        CapitalPilot.objects.create(character_id=3)
        CapitalPilot.objects.create(character_id=4)
        found = {4: {"alliance_id": 500, "corporation_id": 9}}
        with patch.object(
            affiliation, "_lookup_splitting", return_value=found
        ):
            with patch.object(
                affiliation, "esi_names", return_value={}
            ) as names:
                affiliation.refresh_affiliations()
        names.assert_called_once_with([4])

    def test_a_name_esi_cannot_give_keeps_the_stored_one(self):
        CapitalPilot.objects.create(
            character_id=1,
            corporation_id=9,
            corporation_name="Corp Nine",
            alliance_id=500,
            alliance_name="Alliance Five",
        )
        CapitalPilot.objects.create(
            character_id=2,
            corporation_id=9,
            corporation_name="Corp Nine",
            alliance_id=500,
            alliance_name="Alliance Five",
        )
        found = {
            1: {"alliance_id": 500, "corporation_id": 9},
            2: {"alliance_id": 501, "corporation_id": 10},
        }
        with patch.object(affiliation, "names_for", return_value={}):
            with patch.object(affiliation, "_lookup", return_value=found):
                with patch.object(affiliation, "esi_names", return_value={}):
                    affiliation.refresh_affiliations()
        stayed = CapitalPilot.objects.get(character_id=1)
        self.assertEqual(stayed.corporation_name, "Corp Nine")
        self.assertEqual(stayed.alliance_name, "Alliance Five")
        moved = CapitalPilot.objects.get(character_id=2)
        self.assertEqual(moved.corporation_name, "")
        self.assertEqual(moved.alliance_name, "")

    def test_a_bad_id_does_not_block_the_others(self):
        for character_id in (1, 2, 3, 4):
            CapitalPilot.objects.create(character_id=character_id)

        def lookup(ids):
            if 3 in ids:
                raise affiliation.BadId
            return {i: {"alliance_id": 500, "corporation_id": 9} for i in ids}

        with patch.object(affiliation, "_lookup", side_effect=lookup):
            with patch.object(affiliation, "esi_names", return_value={1: "A"}):
                affiliation.refresh_affiliations(limit=100)
        self.assertEqual(
            sorted(
                CapitalPilot.objects.filter(alliance_id=500).values_list(
                    "character_id", flat=True
                )
            ),
            [1, 2, 4],
        )
        self.assertEqual(CapitalPilot.objects.get(character_id=1).name, "A")

    @patch.object(affiliation, "EsiClient")
    def test_esi_down_costs_one_call_not_one_per_pilot(self, client):
        for character_id in range(1, 9):
            CapitalPilot.objects.create(character_id=character_id)
        lookup = client.return_value.get_character_affiliations
        for code in (420, 429, 503):
            lookup.reset_mock()
            lookup.return_value = EsiResponse(response_code=code)
            self.assertEqual(affiliation.refresh_affiliations(), 0)
            self.assertEqual(lookup.call_count, 1)
        self.assertFalse(
            CapitalPilot.objects.exclude(affiliation_checked_at=None).exists()
        )

    def test_an_id_esi_refuses_is_no_longer_a_member(self):
        CapitalPilot.objects.create(character_id=3, alliance_id=500)
        CapitalPilot.objects.create(character_id=4, alliance_id=500)
        found = {4: {"alliance_id": 500, "corporation_id": 9}}
        with patch.object(
            affiliation, "_lookup_splitting", return_value=found
        ):
            with patch.object(affiliation, "esi_names", return_value={}):
                affiliation.refresh_affiliations()
        self.assertIsNone(CapitalPilot.objects.get(character_id=3).alliance_id)

    def test_a_batch_esi_wholly_refuses_changes_no_alliance(self):
        CapitalPilot.objects.create(character_id=3, alliance_id=500)
        with patch.object(affiliation, "_lookup_splitting", return_value={}):
            with patch.object(affiliation, "esi_names", return_value={}):
                affiliation.refresh_affiliations()
        self.assertEqual(
            CapitalPilot.objects.get(character_id=3).alliance_id, 500
        )

    def test_a_pilot_left_unnamed_is_asked_again_soon(self):
        CapitalPilot.objects.create(character_id=3)
        found = {3: {"alliance_id": 500, "corporation_id": 9}}
        with patch.object(affiliation, "_lookup", return_value=found):
            with patch.object(affiliation, "esi_names", return_value={}):
                affiliation.refresh_affiliations()
        checked = CapitalPilot.objects.get(character_id=3)
        due = checked.affiliation_checked_at + timedelta(hours=24)
        self.assertLess(due, timezone.now() + timedelta(hours=2))

    @patch.object(affiliation, "EsiClient")
    def test_only_a_refused_id_splits_the_batch(self, client):
        client.return_value.get_character_affiliations.return_value = (
            EsiResponse(response_code=404)
        )
        with self.assertRaises(affiliation.BadId):
            affiliation._lookup([1])  # pylint: disable=protected-access

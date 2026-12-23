from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from django.test import TestCase

from eveonline.tests.fake_esi_http import FakeEsi, make_response
from feed.helpers.zkill_backfill import backfill_monitored_systems
from feed.management.commands.seed_feed_monitored_systems import (
    seed_from_fixture,
)
from feed.models import FeedKillmail, FeedMonitoredSystem


class ZkillBackfillTestCase(TestCase):
    def setUp(self):
        seed_from_fixture()

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.time.sleep")
    @patch("feed.helpers.zkill_client.requests.get")
    def test_backfill_monitored_systems_ingests_recent_kills(
        self,
        mock_get: MagicMock,
        mock_sleep: MagicMock,
        mock_now: MagicMock,
    ):
        del mock_sleep
        fixed_now = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)
        mock_now.return_value = fixed_now
        kill_time = datetime(2026, 6, 19, 20, 0, 0, tzinfo=timezone.utc)

        def fake_get(url, **kwargs):
            response = MagicMock()
            if "/pastSeconds/" in url:
                if not url.endswith("/page/1/"):
                    response.status_code = 200
                    response.json.return_value = []
                    return response
                response.status_code = 200
                response.json.return_value = [
                    {
                        "killmail_id": 136402789,
                        "zkb": {
                            "hash": "abc123",
                            "npc": False,
                        },
                    }
                ]
                return response
            raise AssertionError(f"Unexpected URL: {url}")

        mock_get.side_effect = fake_get
        # The ESI detail goes through the shared ESI transport.
        FakeEsi().install(self).add(
            "GET",
            "/killmails/136402789/abc123/",
            make_response(
                200,
                {
                    "killmail_id": 136402789,
                    "killmail_time": kill_time.isoformat().replace(
                        "+00:00", "Z"
                    ),
                    "solar_system_id": 30003067,
                    "victim": {"character_id": 1, "ship_type_id": 670},
                    "attackers": [
                        {
                            "character_id": 2,
                            "faction_id": 500002,
                            "ship_type_id": 670,
                            "damage_done": 100,
                            "final_blow": True,
                        }
                    ],
                },
            ),
        )

        stats = backfill_monitored_systems(hours=24, sleep_seconds=0)

        self.assertEqual(stats["inserted"], 1)
        self.assertEqual(FeedKillmail.objects.count(), 1)
        self.assertEqual(
            FeedKillmail.objects.get().killmail_id,
            136402789,
        )

    @patch("feed.helpers.zkill_client.requests.get")
    def test_backfill_skips_existing_killmails(self, mock_get: MagicMock):
        FeedKillmail.objects.create(
            killmail_id=136402789,
            hash="abc123",
            killmail_time=datetime(2026, 6, 19, 20, 0, 0, tzinfo=timezone.utc),
            solar_system_id=30003067,
            raw_killmail={},
        )

        def fake_get(url, **kwargs):
            response = MagicMock()
            if "/pastSeconds/" in url and url.endswith("/page/1/"):
                response.status_code = 200
                response.json.return_value = [
                    {
                        "killmail_id": 136402789,
                        "zkb": {"hash": "abc123", "npc": False},
                    }
                ]
                return response
            response.status_code = 200
            response.json.return_value = []
            return response

        mock_get.side_effect = fake_get

        stats = backfill_monitored_systems(hours=24, sleep_seconds=0)

        self.assertEqual(stats["skipped_existing"], 5)
        self.assertEqual(stats["inserted"], 0)

    def test_backfill_requires_monitored_systems(self):
        FeedMonitoredSystem.objects.all().delete()
        with self.assertRaises(ValueError):
            backfill_monitored_systems(hours=24, sleep_seconds=0)


class BackfillSystemWindowTestCase(TestCase):
    """A battle report's systems: kept even when not monitored."""

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.fetch_esi_killmail")
    @patch("feed.helpers.zkill_backfill.fetch_system_kills_past_seconds")
    def test_keeps_the_window_and_stops_before_it(
        self, mock_list, mock_esi, mock_now
    ):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import backfill_system_window

        system = 30003730
        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        times = {
            1: "2026-11-30T18:30:00Z",  # in the window
            2: "2026-11-30T21:00:00Z",  # after it
            3: "2026-11-30T17:00:00Z",  # before it: stop
        }
        mock_list.side_effect = [
            [
                {"killmail_id": i, "zkb": {"hash": f"h{i}", "totalValue": 1}}
                for i in (2, 1, 3)
            ],
            [{"killmail_id": 9, "zkb": {"hash": "h9"}}],
        ]
        mock_esi.side_effect = lambda killmail_id, _hash: {
            "killmail_id": killmail_id,
            "killmail_time": times[killmail_id],
            "solar_system_id": system,
            "victim": {"character_id": 1},
            "attackers": [{"character_id": 2, "final_blow": True}],
        }

        found = backfill_system_window(
            system,
            start=datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc),
            end=datetime(2026, 11, 30, 19, 30, tzinfo=timezone.utc),
            sleep_seconds=0,
        )

        self.assertEqual(found, [1])
        self.assertEqual(mock_list.call_count, 1)
        self.assertTrue(FeedKillmail.objects.filter(killmail_id=1).exists())
        # Read to place it, but outside the fight: not stored.
        self.assertFalse(FeedKillmail.objects.filter(killmail_id=2).exists())

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.fetch_esi_killmail")
    @patch("feed.helpers.zkill_backfill.fetch_system_kills_past_seconds")
    def test_stops_at_the_esi_read_cap(self, mock_list, mock_esi, mock_now):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import backfill_system_window

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        mock_list.return_value = [
            {"killmail_id": i, "zkb": {"hash": f"h{i}"}} for i in range(1, 6)
        ]
        mock_esi.return_value = None

        backfill_system_window(
            30003730,
            start=datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc),
            end=datetime(2026, 11, 30, 19, 30, tzinfo=timezone.utc),
            sleep_seconds=0,
            max_fetches=2,
        )

        self.assertEqual(mock_esi.call_count, 2)
        self.assertEqual(mock_list.call_count, 1)


def _listed(killmail_id, when, system=30003730, **zkb):
    """One full mail as zKill's monthly listing returns it."""
    return {
        "killmail_id": killmail_id,
        "killmail_time": when,
        "solar_system_id": system,
        "victim": {"character_id": 1, "ship_type_id": 587},
        "attackers": [{"character_id": 2, "final_blow": True}],
        "zkb": {"hash": f"h{killmail_id}", "totalValue": 1, **zkb},
    }


class NullListingEntryTestCase(TestCase):
    """zKill sometimes lists a null in place of a mail: skip it and keep
    walking (MINMATAR-CELERY-PR)."""

    START = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
    END = datetime(2026, 11, 30, 19, 30, tzinfo=timezone.utc)

    def _response(self, entries):
        response = MagicMock()
        response.json.return_value = entries
        return response

    def _walk(self):
        # pylint: disable-next=import-outside-toplevel
        from feed.helpers.zkill_backfill import backfill_system_window

        return backfill_system_window(
            30003730, start=self.START, end=self.END, sleep_seconds=0
        )

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.fetch_esi_killmail")
    @patch("feed.helpers.zkill_backfill.zkill_get")
    def test_recent_window_skips_a_null(self, mock_get, mock_esi, mock_now):
        mock_now.return_value = datetime(2026, 12, 1, tzinfo=timezone.utc)
        mail = _listed(1, "2026-11-30T18:30:00Z")
        mock_get.side_effect = [
            self._response(
                [None, {"killmail_id": 1, "zkb": mail["zkb"]}, None]
            ),
            self._response([]),
        ]
        mock_esi.return_value = {
            key: value for key, value in mail.items() if key != "zkb"
        }

        self.assertEqual(self._walk(), [1])

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.zkill_get")
    def test_month_walk_skips_a_null(self, mock_get, mock_now):
        mock_now.return_value = datetime(2026, 12, 20, tzinfo=timezone.utc)
        mock_get.side_effect = [
            self._response(
                [
                    None,
                    _listed(1, "2026-11-30T18:30:00Z"),
                    _listed(2, "2026-11-30T17:00:00Z"),
                ]
            ),
        ]

        self.assertEqual(self._walk(), [1])


class BackfillOldWindowTestCase(TestCase):
    """A battle older than zKill's pastSeconds reach: read by month."""

    def _response(self, entries):
        response = MagicMock()
        response.json.return_value = entries
        response.raise_for_status.return_value = None
        return response

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.fetch_esi_killmail")
    @patch("feed.helpers.zkill_backfill.zkill_get")
    def test_walks_the_month_without_esi_reads(
        self, mock_get, mock_esi, mock_now
    ):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import backfill_system_window

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        mock_get.side_effect = [
            # Page 1: all after the battle.
            self._response(
                [
                    _listed(30, "2026-11-20T10:00:00Z"),
                    _listed(29, "2026-11-10T10:00:00Z"),
                ]
            ),
            # Page 2: the battle, an NPC kill, then one before it: stop.
            self._response(
                [
                    _listed(21, "2026-11-07T18:30:00Z"),
                    _listed(20, "2026-11-07T18:10:00Z", npc=True),
                    _listed(19, "2026-11-07T17:59:00Z"),
                    _listed(10, "2026-11-07T15:00:00Z"),
                ]
            ),
        ]

        found = backfill_system_window(
            30003730,
            start=datetime(2026, 11, 7, 17, 0, tzinfo=timezone.utc),
            end=datetime(2026, 11, 7, 19, 0, tzinfo=timezone.utc),
            sleep_seconds=0,
        )

        self.assertEqual(found, [21, 19])
        mock_esi.assert_not_called()
        self.assertEqual(mock_get.call_count, 2)
        self.assertIn(
            "/kills/solarSystemID/30003730/year/2026/month/11/page/2/",
            mock_get.call_args_list[1].args[0],
        )
        self.assertEqual(
            set(FeedKillmail.objects.values_list("killmail_id", flat=True)),
            {21, 19},
        )

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.zkill_get")
    def test_a_window_across_months_reads_both(self, mock_get, mock_now):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import backfill_system_window

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        mock_get.side_effect = [
            self._response([_listed(5, "2026-11-01T00:20:00Z")]),
            self._response([]),
            self._response([_listed(4, "2026-10-31T23:40:00Z")]),
            self._response([]),
        ]

        found = backfill_system_window(
            30003730,
            start=datetime(2026, 10, 31, 23, 30, tzinfo=timezone.utc),
            end=datetime(2026, 11, 1, 1, 30, tzinfo=timezone.utc),
            sleep_seconds=0,
        )

        self.assertEqual(found, [5, 4])
        urls = [call.args[0] for call in mock_get.call_args_list]
        self.assertIn("/year/2026/month/11/page/1/", urls[0])
        self.assertIn("/year/2026/month/10/page/1/", urls[2])

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.zkill_get")
    def test_zkill_not_answering_raises_with_what_it_found(
        self, mock_get, mock_now
    ):
        # pylint: disable=import-outside-toplevel
        import requests

        from feed.helpers.zkill_backfill import (
            ZkillUnavailable,
            backfill_system_window,
        )

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        mock_get.side_effect = [
            self._response([_listed(21, "2026-11-07T18:30:00Z")]),
            requests.ConnectionError("down"),
        ]

        with self.assertRaises(ZkillUnavailable) as raised:
            backfill_system_window(
                30003730,
                start=datetime(2026, 11, 7, 17, 0, tzinfo=timezone.utc),
                end=datetime(2026, 11, 7, 19, 0, tzinfo=timezone.utc),
                sleep_seconds=0,
            )
        self.assertEqual(raised.exception.found, [21])

    def test_window_months(self):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import window_months

        self.assertEqual(
            window_months(
                datetime(2025, 12, 31, 23, 0, tzinfo=timezone.utc),
                datetime(2026, 1, 1, 1, 0, tzinfo=timezone.utc),
            ),
            [(2026, 1), (2025, 12)],
        )


class MonthPageSearchTestCase(TestCase):
    """A fight deep in a busy month: skip the pages after it."""

    def _pages(self, mock_get, pages):
        def answer(url, **_kwargs):
            page = int(url.rstrip("/").rsplit("/", 1)[1])
            response = MagicMock()
            response.raise_for_status.return_value = None
            response.json.return_value = pages(page)
            return response

        mock_get.side_effect = answer

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.zkill_get")
    def test_gallops_to_the_fight(self, mock_get, mock_now):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import backfill_system_window

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )

        def pages(page):
            if page < 8:
                return [_listed(1000 - page, f"2026-11-{29 - page}T10:00:00Z")]
            if page == 8:
                return [
                    _listed(50, "2026-11-02T18:30:00Z"),
                    _listed(49, "2026-11-02T10:00:00Z"),
                ]
            return [_listed(10 - page, "2026-11-01T10:00:00Z")]

        self._pages(mock_get, pages)
        found = backfill_system_window(
            30003730,
            start=datetime(2026, 11, 2, 17, 0, tzinfo=timezone.utc),
            end=datetime(2026, 11, 2, 19, 0, tzinfo=timezone.utc),
            sleep_seconds=0,
        )

        self.assertEqual(found, [50])
        read = {
            int(call.args[0].rstrip("/").rsplit("/", 1)[1])
            for call in mock_get.call_args_list
        }
        self.assertEqual(read, {1, 2, 4, 6, 7, 8})

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.zkill_get")
    def test_a_month_past_the_page_cap_is_unavailable(
        self, mock_get, mock_now
    ):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import (
            ZkillUnavailable,
            _month_window,
        )

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        self._pages(
            mock_get, lambda page: [_listed(page, "2026-11-20T10:00:00Z")]
        )
        with self.assertRaises(ZkillUnavailable):
            _month_window(
                30003730,
                start=datetime(2026, 11, 2, 17, 0, tzinfo=timezone.utc),
                end=datetime(2026, 11, 2, 19, 0, tzinfo=timezone.utc),
                sleep_seconds=0,
                max_pages=4,
            )

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.zkill_get")
    def test_a_refusal_object_is_unavailable(self, mock_get, mock_now):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import (
            ZkillUnavailable,
            backfill_system_window,
        )

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        self._pages(mock_get, lambda page: {"error": "slow down"})
        with self.assertRaises(ZkillUnavailable):
            backfill_system_window(
                30003730,
                start=datetime(2026, 11, 2, 17, 0, tzinfo=timezone.utc),
                end=datetime(2026, 11, 2, 19, 0, tzinfo=timezone.utc),
                sleep_seconds=0,
            )


class RecentWindowUnavailableTestCase(TestCase):
    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.fetch_system_kills_past_seconds")
    def test_past_seconds_failure_raises(self, mock_list, mock_now):
        # pylint: disable=import-outside-toplevel
        import requests

        from feed.helpers.zkill_backfill import (
            ZkillUnavailable,
            backfill_system_window,
        )

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        mock_list.side_effect = requests.ConnectionError("down")
        with self.assertRaises(ZkillUnavailable):
            backfill_system_window(
                30003730,
                start=datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc),
                end=datetime(2026, 11, 30, 19, 30, tzinfo=timezone.utc),
                sleep_seconds=0,
            )

    @patch("feed.helpers.zkill_backfill.timezone.now")
    @patch("feed.helpers.zkill_backfill.fetch_esi_killmail")
    @patch("feed.helpers.zkill_backfill.fetch_system_kills_past_seconds")
    def test_an_unreadable_esi_body_is_unavailable(
        self, mock_list, mock_esi, mock_now
    ):
        # pylint: disable=import-outside-toplevel
        from feed.helpers.zkill_backfill import (
            ZkillUnavailable,
            backfill_system_window,
        )

        mock_now.return_value = datetime(
            2026, 12, 1, 0, 0, tzinfo=timezone.utc
        )
        mock_list.return_value = [
            {"killmail_id": 123456789, "zkb": {"hash": "abc"}}
        ]
        mock_esi.side_effect = ValueError("Expecting value")
        with self.assertRaises(ZkillUnavailable):
            backfill_system_window(
                30003730,
                start=datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc),
                end=datetime(2026, 11, 30, 19, 30, tzinfo=timezone.utc),
                sleep_seconds=0,
            )

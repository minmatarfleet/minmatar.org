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

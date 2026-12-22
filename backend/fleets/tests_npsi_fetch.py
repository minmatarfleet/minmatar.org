"""The NPSI feed is fetched on the address that was checked, its body is
capped, and one feed can't make the bot DM every FC it names at once."""

import socket
from datetime import timedelta
from unittest.mock import MagicMock, patch

import requests
from django.utils import timezone

from app import safe_fetch
from app.test import TestCase
from fleets.helpers import npsi_ingest
from fleets.helpers.npsi_ingest import poll_npsi_source, read_feed
from fleets.models import NpsiEventSource, NpsiExternalEvent

PUBLIC = [(2, 1, 6, "", ("93.184.216.34", 0))]
PRIVATE = [(2, 1, 6, "", ("10.0.0.5", 0))]


def response(body: bytes, redirect: bool = False):
    reply = requests.Response()
    reply.status_code = 302 if redirect else 200
    reply.raw = MagicMock()
    reply.iter_content = lambda chunk_size=1: iter([body])
    reply.json = lambda: __import__("json").loads(body)
    return reply


class FeedFetchTestCase(TestCase):
    def test_the_connection_goes_to_the_checked_address(self):
        seen = {}

        def get(url, **kwargs):
            seen["pin"] = safe_fetch.pinned_address("feeds.example")
            seen["stream"] = kwargs.get("stream")
            return response(b"[]")

        with (
            patch("app.safe_fetch.socket.getaddrinfo", return_value=PUBLIC),
            patch("fleets.helpers.npsi_ingest.requests.get", side_effect=get),
        ):
            payload, error = read_feed("https://feeds.example/npsi.json")
        self.assertEqual(([], ""), (payload, error))
        self.assertEqual("93.184.216.34", seen["pin"])
        self.assertTrue(seen["stream"])

    def test_a_name_that_answers_privately_the_second_time_is_not_fetched(
        self,
    ):
        # The first lookup (the URL check) says public, the second (the one
        # that is pinned) says private: nothing is fetched.
        with (
            patch(
                "app.safe_fetch.socket.getaddrinfo",
                side_effect=[PUBLIC, PRIVATE],
            ),
            patch("fleets.helpers.npsi_ingest.requests.get") as get,
        ):
            payload, error = read_feed("https://rebind.example/npsi.json")
        get.assert_not_called()
        self.assertIsNone(payload)
        self.assertIn("public address", error)

    def test_the_local_test_feed_goes_through_the_checked_fetch(self):
        from fleets.helpers.npsi_local import (  # pylint: disable=import-outside-toplevel
            fetch_next_feed_item,
        )

        source = NpsiEventSource(feed_url="https://rebind.example/npsi.json")
        with (
            patch("app.safe_fetch.socket.getaddrinfo", return_value=PRIVATE),
            patch("fleets.helpers.npsi_ingest.requests.get") as get,
        ):
            with self.assertRaises(requests.RequestException):
                fetch_next_feed_item(source)
        get.assert_not_called()

    def test_a_feed_over_the_size_cap_is_refused(self):
        big = b"[" + b" " * (npsi_ingest.MAX_FEED_BYTES + 1) + b"]"
        with (
            patch("app.safe_fetch.socket.getaddrinfo", return_value=PUBLIC),
            patch(
                "fleets.helpers.npsi_ingest.requests.get",
                return_value=response(big),
            ),
        ):
            payload, error = read_feed("https://feeds.example/npsi.json")
        self.assertIsNone(payload)
        self.assertIn("larger than", error)

    def connect_calls(self):
        """Record where the sockets go; every connection then stops."""
        calls = []

        def real(address, *args, **kwargs):
            calls.append(address)
            raise OSError("stop")

        patcher = patch.object(safe_fetch, "_real_create_connection", real)
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls

    def test_inside_a_pin_only_the_checked_host_connects(self):
        calls = self.connect_calls()
        with safe_fetch.pinned_to("feeds.example", "93.184.216.34"):
            for host in ("feeds.example", "FEEDS.example."):
                with self.assertRaises(OSError):
                    safe_fetch.create_connection((host, 443))
            with self.assertRaises(safe_fetch.UnpinnedHost):
                safe_fetch.create_connection(("other.example", 443))
        with self.assertRaises(OSError):
            safe_fetch.create_connection(("feeds.example", 443))
        self.assertEqual(
            [
                ("93.184.216.34", 443),
                ("93.184.216.34", 443),
                ("feeds.example", 443),
            ],
            calls,
        )

    def test_an_international_name_connects_to_the_checked_address(self):
        calls = self.connect_calls()
        with (
            patch.dict("os.environ", {"no_proxy": "*"}),
            patch(
                "app.safe_fetch.socket.getaddrinfo", return_value=PUBLIC
            ) as lookup,
        ):
            payload, _ = read_feed("https://bücher.example/npsi.json")
        self.assertIsNone(payload)
        self.assertEqual([("93.184.216.34", 443)], calls)
        # The name looked up is the one the HTTP library connects to.
        self.assertEqual(
            {"xn--bcher-kva.example"},
            {call.args[0] for call in lookup.call_args_list},
        )

    def test_a_name_that_does_not_resolve_is_not_fetched(self):
        with (
            patch(
                "app.safe_fetch.socket.getaddrinfo",
                side_effect=socket.gaierror("no such host"),
            ),
            patch("fleets.helpers.npsi_ingest.requests.get") as get,
        ):
            payload, error = read_feed("https://nowhere.example/npsi.json")
        get.assert_not_called()
        self.assertIsNone(payload)
        self.assertEqual("unreachable", npsi_ingest.feed_error_kind(error))

    def test_public_address_refuses_what_it_cannot_vouch_for(self):
        for infos in (PUBLIC + PRIVATE, []):
            with patch(
                "app.safe_fetch.socket.getaddrinfo", return_value=infos
            ):
                with self.assertRaises(safe_fetch.UnsafeAddress):
                    safe_fetch.public_address("mixed.example")
        with patch(
            "app.safe_fetch.socket.getaddrinfo",
            side_effect=socket.gaierror("no such host"),
        ):
            with self.assertRaises(safe_fetch.UnresolvedHost):
                safe_fetch.public_address("nowhere.example")
        with self.assertRaises(safe_fetch.UnsafeAddress):
            safe_fetch.public_address("bad name\u2024é..example")


class FcDmCapTestCase(TestCase):
    def test_a_feed_notifies_at_most_the_cap_per_poll(self):
        source = NpsiEventSource.objects.create(
            name="Feed",
            feed_url="https://feeds.example/npsi.json",
            fc_character_name="Some FC",
        )
        start = timezone.now() + timedelta(days=1)
        items = [
            {
                "summary": f"Fleet {n}",
                "start": (start + timedelta(minutes=n)).isoformat(),
                "character_name": f"Alliance FC {n}",
            }
            for n in range(npsi_ingest.MAX_FC_DMS_PER_POLL + 5)
        ]
        with (
            patch.object(npsi_ingest, "read_feed", return_value=(items, "")),
            patch.object(npsi_ingest, "notify_fc", return_value=None) as dm,
        ):
            stats = poll_npsi_source(source)
        self.assertEqual(npsi_ingest.MAX_FC_DMS_PER_POLL, dm.call_count)
        self.assertEqual(npsi_ingest.MAX_FC_DMS_PER_POLL, stats["notified"])
        waiting = NpsiExternalEvent.objects.filter(
            status=NpsiExternalEvent.Status.SEEN
        ).count()
        self.assertEqual(5, waiting)

    def test_a_feed_longer_than_the_cap_is_cut(self):
        source = NpsiEventSource.objects.create(
            name="Feed",
            feed_url="https://feeds.example/npsi.json",
            fc_character_name="Some FC",
        )
        start = timezone.now() + timedelta(days=1)
        items = [
            {
                "summary": f"F{n}",
                "start": (start + timedelta(minutes=n)).isoformat(),
            }
            for n in range(npsi_ingest.MAX_FEED_EVENTS + 20)
        ]
        with (
            patch.object(npsi_ingest, "read_feed", return_value=(items, "")),
            patch.object(
                npsi_ingest, "notify_fc", return_value="No default audience"
            ),
        ):
            stats = poll_npsi_source(source)
        self.assertEqual(npsi_ingest.MAX_FEED_EVENTS, stats["upserted"])

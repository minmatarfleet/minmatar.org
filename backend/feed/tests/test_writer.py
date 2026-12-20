from __future__ import annotations

from unittest.mock import patch

from django.db import OperationalError, transaction
from django.db.models.query import QuerySet
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from feed.models import (
    FeedEvent,
    FeedEventFleetLink,
    FeedEventKillmailLink,
    FeedKillmail,
)
from feed.rollups.types import RollupResult
from feed.rollups.writer import (
    _apply_upgrade_metadata,
    _sync_fleet_links,
    _sync_killmail_links,
    write_rollup_results,
)


class WriterTestCase(TestCase):
    def test_write_rollup_results_updates_existing_event(self):
        cluster_key = "fleet_active:30002542:500002:2026-06-19T20:00"
        write_rollup_results(
            [
                RollupResult(
                    kind=FeedEvent.Kind.FLEET_ACTIVE,
                    occurred_at=timezone.now(),
                    title="Minmatar fleet active",
                    subheader="Auga · 8 kills · 10 pilots",
                    preview="Active on front lines.",
                    body="",
                    accent=FeedEvent.Accent.MILITIA,
                    payload={"system_id": 30002542},
                    rollup_code="fleet_active",
                    rollup_version=1,
                    cluster_key=cluster_key,
                )
            ]
        )
        write_rollup_results(
            [
                RollupResult(
                    kind=FeedEvent.Kind.FLEET_ACTIVE,
                    occurred_at=timezone.now(),
                    title="Minmatar fleet active",
                    subheader="Auga · 12 kills · 14 pilots",
                    preview="Heavy fighting.",
                    body="",
                    accent=FeedEvent.Accent.MILITIA,
                    payload={"system_id": 30002542, "kills": 12},
                    rollup_code="fleet_active",
                    rollup_version=1,
                    cluster_key=cluster_key,
                )
            ]
        )

        events = FeedEvent.objects.filter(
            rollup_code="fleet_active",
            cluster_key=cluster_key,
        )
        self.assertEqual(events.count(), 1)
        self.assertEqual(events.get().subheader, "Auga · 12 kills · 14 pilots")

    def test_write_coalesces_duplicate_fleet_active_events(self):
        now = timezone.now()
        related = "fleet_engagement:30002542:500002:2026-06-19T20:00"
        # Two pre-existing duplicate cards for the same engagement, keyed
        # differently (the old bug).
        for start in ("2026-06-19T20:00", "2026-06-19T20:05"):
            FeedEvent.objects.create(
                kind=FeedEvent.Kind.FLEET_ACTIVE,
                rollup_code="fleet_active",
                cluster_key=f"fleet_active:30002542:500002:{start}",
                occurred_at=now,
                title="Medium Minmatar gang active",
                subheader="",
                preview="",
                body="",
                accent=FeedEvent.Accent.MILITIA,
                payload={
                    "system_id": 30002542,
                    "faction": "minmatar",
                    "related_cluster_key": related,
                    "engagement_tier": "medium",
                    "kills": 14,
                    "pilots": 12,
                },
                rollup_version=1,
            )
        self.assertEqual(
            FeedEvent.objects.filter(rollup_code="fleet_active").count(), 2
        )

        write_rollup_results(
            [
                RollupResult(
                    kind=FeedEvent.Kind.FLEET_ACTIVE,
                    occurred_at=now,
                    title="Major Minmatar fleet active",
                    subheader="",
                    preview="",
                    body="",
                    accent=FeedEvent.Accent.MILITIA,
                    payload={
                        "system_id": 30002542,
                        "faction": "minmatar",
                        "related_cluster_key": related,
                        "engagement_tier": "major",
                        "kills": 60,
                        "pilots": 45,
                    },
                    rollup_code="fleet_active",
                    rollup_version=1,
                    cluster_key="fleet_active:30002542:500002:2026-06-19T20:00",
                )
            ]
        )

        events = FeedEvent.objects.filter(rollup_code="fleet_active")
        self.assertEqual(events.count(), 1)
        event = events.get()
        self.assertEqual(event.payload.get("engagement_tier"), "major")
        self.assertEqual(event.payload.get("previous_tier"), "medium")
        self.assertIsNotNone(event.payload.get("upgraded_at"))

    def test_write_coalesces_duplicate_fleet_active_events_with_killmail_links(
        self,
    ):
        now = timezone.now()
        related = "fleet_engagement:30002542:500002:2026-06-19T21:00"
        keep = FeedEvent.objects.create(
            kind=FeedEvent.Kind.FLEET_ACTIVE,
            rollup_code="fleet_active",
            cluster_key="fleet_active:30002542:500002:2026-06-19T21:00",
            occurred_at=now,
            title="Medium Minmatar gang active",
            subheader="",
            preview="",
            body="",
            accent=FeedEvent.Accent.MILITIA,
            payload={
                "system_id": 30002542,
                "faction": "minmatar",
                "related_cluster_key": related,
                "engagement_tier": "medium",
                "kills": 14,
                "pilots": 12,
            },
            rollup_version=1,
        )
        dup = FeedEvent.objects.create(
            kind=FeedEvent.Kind.FLEET_ACTIVE,
            rollup_code="fleet_active",
            cluster_key="fleet_active:30002542:500002:2026-06-19T21:05",
            occurred_at=now,
            title="Medium Minmatar gang active",
            subheader="",
            preview="",
            body="",
            accent=FeedEvent.Accent.MILITIA,
            payload={
                "system_id": 30002542,
                "faction": "minmatar",
                "related_cluster_key": related,
                "engagement_tier": "medium",
                "kills": 14,
                "pilots": 12,
            },
            rollup_version=1,
        )
        km = FeedKillmail.objects.create(
            killmail_id=137371130,
            hash="def",
            killmail_time=now,
            solar_system_id=30002542,
            raw_killmail={},
        )
        FeedEventKillmailLink.objects.create(feed_event=dup, feed_killmail=km)

        write_rollup_results(
            [
                RollupResult(
                    kind=FeedEvent.Kind.FLEET_ACTIVE,
                    occurred_at=now,
                    title="Major Minmatar fleet active",
                    subheader="",
                    preview="",
                    body="",
                    accent=FeedEvent.Accent.MILITIA,
                    payload={
                        "system_id": 30002542,
                        "faction": "minmatar",
                        "related_cluster_key": related,
                        "engagement_tier": "major",
                        "kills": 60,
                        "pilots": 45,
                    },
                    rollup_code="fleet_active",
                    rollup_version=1,
                    cluster_key=keep.cluster_key,
                    killmail_ids=[km.killmail_id],
                )
            ]
        )

        events = FeedEvent.objects.filter(rollup_code="fleet_active")
        self.assertEqual(events.count(), 1)
        survivor = events.get()
        self.assertEqual(survivor.pk, keep.pk)
        self.assertFalse(FeedEvent.objects.filter(pk=dup.pk).exists())
        self.assertEqual(
            FeedEventKillmailLink.objects.filter(feed_killmail=km).count(),
            1,
        )
        self.assertTrue(
            FeedEventKillmailLink.objects.filter(
                feed_event=survivor, feed_killmail=km
            ).exists()
        )

    def test_write_keeps_distinct_fleet_active_events_apart(self):
        now = timezone.now()
        # A different system/faction engagement must not be coalesced.
        FeedEvent.objects.create(
            kind=FeedEvent.Kind.FLEET_ACTIVE,
            rollup_code="fleet_active",
            cluster_key="fleet_active:30002539:500003:2026-06-19T20:00",
            occurred_at=now,
            title="Medium Amarr gang active",
            subheader="",
            preview="",
            body="",
            accent=FeedEvent.Accent.AMARR,
            payload={
                "system_id": 30002539,
                "faction": "amarr",
                "related_cluster_key": "fleet_engagement:30002539:500003:x",
                "engagement_tier": "medium",
            },
            rollup_version=1,
        )

        write_rollup_results(
            [
                RollupResult(
                    kind=FeedEvent.Kind.FLEET_ACTIVE,
                    occurred_at=now,
                    title="Medium Minmatar gang active",
                    subheader="",
                    preview="",
                    body="",
                    accent=FeedEvent.Accent.MILITIA,
                    payload={
                        "system_id": 30002542,
                        "faction": "minmatar",
                        "related_cluster_key": "fleet_engagement:30002542:500002:y",
                        "engagement_tier": "medium",
                    },
                    rollup_code="fleet_active",
                    rollup_version=1,
                    cluster_key="fleet_active:30002542:500002:2026-06-19T20:00",
                )
            ]
        )

        self.assertEqual(
            FeedEvent.objects.filter(rollup_code="fleet_active").count(), 2
        )

    def test_sync_killmail_links_is_idempotent(self):
        event = FeedEvent.objects.create(
            kind=FeedEvent.Kind.FLEET_ACTIVE,
            rollup_code="fleet_active",
            cluster_key="fleet_active:30002542:500002:idempotent",
            occurred_at=timezone.now(),
            title="Fleet",
            subheader="",
            preview="",
            body="",
            accent=FeedEvent.Accent.MILITIA,
            payload={},
            rollup_version=1,
        )
        km = FeedKillmail.objects.create(
            killmail_id=137371129,
            hash="abc",
            killmail_time=timezone.now(),
            solar_system_id=30002542,
            raw_killmail={},
        )
        _sync_killmail_links(event, [km.killmail_id])
        _sync_killmail_links(event, [km.killmail_id])
        # Concurrent create path: existing link + bulk_create ignore_conflicts
        FeedEventKillmailLink.objects.bulk_create(
            [FeedEventKillmailLink(feed_event=event, feed_killmail=km)],
            ignore_conflicts=True,
        )
        self.assertEqual(
            FeedEventKillmailLink.objects.filter(feed_event=event).count(), 1
        )

    def test_apply_upgrade_metadata_tolerates_deleted_event(self):
        event = FeedEvent.objects.create(
            kind=FeedEvent.Kind.FLEET_ACTIVE,
            rollup_code="fleet_active",
            cluster_key="fleet_active:30002542:500002:deleted",
            occurred_at=timezone.now(),
            title="Major fleet",
            subheader="",
            preview="",
            body="",
            accent=FeedEvent.Accent.MILITIA,
            payload={"engagement_tier": "major", "kills": 60, "pilots": 40},
            rollup_version=1,
        )
        prior = [{"engagement_tier": "medium", "kills": 14, "pilots": 12}]
        event_pk = event.pk
        FeedEvent.objects.filter(pk=event_pk).delete()
        # Must not raise DatabaseError when the row was concurrently deleted.
        _apply_upgrade_metadata(event, prior)
        self.assertFalse(FeedEvent.objects.filter(pk=event_pk).exists())


DEADLOCK = OperationalError(
    1213, "Deadlock found when trying to get lock; try restarting transaction"
)


def _deadlock_once():
    """A bulk_create that deadlocks on its first call, then runs for real."""
    real = QuerySet.bulk_create
    calls = {"n": 0}

    def fake(self, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise DEADLOCK
        return real(self, *args, **kwargs)

    return fake, calls


def _make_event(key: str) -> FeedEvent:
    return FeedEvent.objects.create(
        kind=FeedEvent.Kind.FLEET_ACTIVE,
        rollup_code="fleet_active",
        cluster_key=f"fleet_active:30002542:500002:{key}",
        occurred_at=timezone.now(),
        title="Fleet",
        subheader="",
        preview="",
        body="",
        accent=FeedEvent.Accent.MILITIA,
        payload={},
        rollup_version=1,
    )


def _make_killmails(*killmail_ids: int) -> list[FeedKillmail]:
    return [
        FeedKillmail.objects.create(
            killmail_id=killmail_id,
            hash=f"h{killmail_id}",
            killmail_time=timezone.now(),
            solar_system_id=30002542,
            raw_killmail={},
        )
        for killmail_id in killmail_ids
    ]


class LinkDeadlockTestCase(TransactionTestCase):
    """#3595: overlapping writers deadlock on the INSERT IGNORE of links.

    A TransactionTestCase, because the writer runs in autocommit in the
    rollup task and a deadlock is only retried outside a transaction.
    """

    def setUp(self):
        sleep = patch("eveonline.helpers.db_sync.time.sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def test_killmail_links_survive_a_deadlock(self):
        event = _make_event("deadlock")
        _make_killmails(137371130, 137371129)
        fake, calls = _deadlock_once()

        with patch.object(QuerySet, "bulk_create", fake):
            _sync_killmail_links(event, [137371129, 137371130])

        self.assertEqual(2, calls["n"])
        self.assertEqual(
            2, FeedEventKillmailLink.objects.filter(feed_event=event).count()
        )

    def test_fleet_links_survive_a_deadlock(self):
        event = _make_event("fleet-deadlock")
        fake, calls = _deadlock_once()

        with patch.object(QuerySet, "bulk_create", fake):
            _sync_fleet_links(event, [42, 41, 42])

        self.assertEqual(2, calls["n"])
        self.assertEqual(
            [41, 42],
            sorted(
                FeedEventFleetLink.objects.filter(
                    feed_event=event
                ).values_list("fleet_instance_id", flat=True)
            ),
        )

    def test_killmail_links_insert_in_id_order(self):
        event = _make_event("order")
        killmails = _make_killmails(137371133, 137371131, 137371132)
        inserted: list[int] = []
        real = QuerySet.bulk_create

        def spy(self, objs, *args, **kwargs):
            inserted.extend(obj.feed_killmail_id for obj in objs)
            return real(self, objs, *args, **kwargs)

        with patch.object(QuerySet, "bulk_create", spy):
            _sync_killmail_links(event, [137371132, 137371133, 137371131])

        self.assertEqual(sorted(km.id for km in killmails), inserted)

    def test_a_deadlock_that_keeps_happening_still_raises(self):
        event = _make_event("stuck")
        _make_killmails(137371134)

        with patch.object(QuerySet, "bulk_create", side_effect=DEADLOCK):
            with self.assertRaises(OperationalError):
                _sync_killmail_links(event, [137371134])

    def test_other_database_errors_are_not_retried(self):
        event = _make_event("other-error")
        _make_killmails(137371135)
        error = OperationalError(2006, "MySQL server has gone away")

        with patch.object(
            QuerySet, "bulk_create", side_effect=error
        ) as bulk_create:
            with self.assertRaises(OperationalError):
                _sync_killmail_links(event, [137371135])

        self.assertEqual(1, bulk_create.call_count)

    def test_a_deadlock_inside_a_transaction_is_not_retried(self):
        event = _make_event("in-transaction")
        _make_killmails(137371136)

        with patch.object(
            QuerySet, "bulk_create", side_effect=DEADLOCK
        ) as bulk_create:
            with self.assertRaises(OperationalError):
                with transaction.atomic():
                    _sync_killmail_links(event, [137371136])

        self.assertEqual(1, bulk_create.call_count)

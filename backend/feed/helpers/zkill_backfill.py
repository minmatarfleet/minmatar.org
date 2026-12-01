from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

import requests
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from feed.helpers.ingest import upsert_feed_killmail_from_raw
from feed.helpers.killmail_classify import is_npc_kill
from feed.helpers.monitored_systems import get_monitored_system_ids
from feed.helpers.zkill_client import (
    ZKILL_API_BASE,
    fetch_esi_killmail,
    zkill_get,
)
from feed.models import FeedKillmail

logger = logging.getLogger(__name__)

ZKILL_MAX_PAST_SECONDS = 7 * 24 * 60 * 60
ZKILL_PAST_SECONDS_URL = (
    ZKILL_API_BASE + "/kills/solarSystemID/{system_id}/"
    "pastSeconds/{past_seconds}/page/{page}/"
)


def _empty_stats() -> dict[str, int]:
    return {
        "systems": 0,
        "listed": 0,
        "skipped_existing": 0,
        "skipped_npc": 0,
        "skipped_time": 0,
        "inserted": 0,
        "discarded": 0,
        "errors": 0,
    }


def fetch_system_kills_past_seconds(
    solar_system_id: int,
    *,
    past_seconds: int,
    page: int = 1,
) -> list[dict]:
    url = ZKILL_PAST_SECONDS_URL.format(
        system_id=solar_system_id,
        past_seconds=past_seconds,
        page=page,
    )
    response = zkill_get(url)
    response.raise_for_status()
    kills = response.json()
    return kills if isinstance(kills, list) else []


def _process_backfill_entry(
    entry: dict,
    *,
    cutoff: datetime,
    allowlist: frozenset[int],
    sleep_seconds: float,
) -> str:
    killmail_id = entry.get("killmail_id")
    zkb = entry.get("zkb") or {}
    killmail_hash = zkb.get("hash")
    if not killmail_id or not killmail_hash:
        return "errors"
    if is_npc_kill(zkb):
        return "skipped_npc"
    if FeedKillmail.objects.filter(killmail_id=killmail_id).exists():
        return "skipped_existing"

    raw = fetch_esi_killmail(killmail_id, killmail_hash)
    if raw is None:
        return "errors"

    killmail_time = parse_datetime(raw.get("killmail_time", ""))
    if killmail_time is not None and killmail_time < cutoff:
        return "skipped_time"

    result = upsert_feed_killmail_from_raw(
        raw,
        zkb_meta=zkb,
        allowlist=allowlist,
    )
    if sleep_seconds > 0:
        time.sleep(sleep_seconds)
    return "inserted" if result else "discarded"


def _backfill_system(
    solar_system_id: int,
    *,
    past_seconds: int,
    cutoff: datetime,
    allowlist: frozenset[int],
    stats: dict[str, int],
    sleep_seconds: float,
    max_pages_per_system: int,
) -> None:
    for page in range(1, max_pages_per_system + 1):
        try:
            entries = fetch_system_kills_past_seconds(
                solar_system_id,
                past_seconds=past_seconds,
                page=page,
            )
        except requests.RequestException as exc:
            logger.warning(
                "zKill backfill failed system=%s page=%s: %s",
                solar_system_id,
                page,
                exc,
            )
            stats["errors"] += 1
            return

        if not entries:
            return

        for entry in entries:
            stats["listed"] += 1
            outcome = _process_backfill_entry(
                entry,
                cutoff=cutoff,
                allowlist=allowlist,
                sleep_seconds=sleep_seconds,
            )
            stats[outcome] += 1


def backfill_monitored_systems(
    *,
    hours: int = 24,
    sleep_seconds: float = 0.25,
    max_pages_per_system: int = 20,
) -> dict[str, int]:
    """Pull recent zKill kills for all monitored systems and ingest via ESI."""
    if hours <= 0:
        raise ValueError("hours must be positive")

    past_seconds = min(int(hours * 3600), ZKILL_MAX_PAST_SECONDS)
    cutoff = timezone.now() - timedelta(hours=hours)
    allowlist = get_monitored_system_ids(force_refresh=True)
    if not allowlist:
        raise ValueError(
            "No active FeedMonitoredSystem rows; seed systems first"
        )

    stats = _empty_stats()
    for solar_system_id in sorted(allowlist):
        stats["systems"] += 1
        _backfill_system(
            solar_system_id,
            past_seconds=past_seconds,
            cutoff=cutoff,
            allowlist=allowlist,
            stats=stats,
            sleep_seconds=sleep_seconds,
            max_pages_per_system=max_pages_per_system,
        )
    return stats


def backfill_system_window(
    solar_system_id: int,
    *,
    start: datetime,
    end: datetime,
    sleep_seconds: float = 0.25,
    max_pages: int = 10,
    max_fetches: int = 300,
) -> list[int]:
    """Pull one system's killmails between ``start`` and ``end`` into the
    feed and return their ids, ones the feed already held included.

    For a battle report (``campaigns/services/battle_reports.py``): the
    system need not be monitored, so the mails are kept with the system as
    the allowlist. zKill lists newest first and only reaches back
    ``ZKILL_MAX_PAST_SECONDS``; the walk stops on the first page that ends
    before ``start``. zKill gives no times, so mails the feed lacks are read
    from ESI to place them; only the ones inside the window are kept, and
    at most ``max_fetches`` ESI reads are spent per system. Run it from a
    task, never a request.
    """
    past_seconds = int((timezone.now() - start).total_seconds()) + 3600
    if past_seconds > ZKILL_MAX_PAST_SECONDS:
        return []
    allowlist = frozenset({solar_system_id})
    found: list[int] = []
    budget = {"fetches": 0}
    for page in range(1, max_pages + 1):
        try:
            entries = fetch_system_kills_past_seconds(
                solar_system_id, past_seconds=past_seconds, page=page
            )
        except requests.RequestException as exc:
            logger.warning(
                "zKill window fetch failed system=%s page=%s: %s",
                solar_system_id,
                page,
                exc,
            )
            break
        if not entries:
            break
        reached_start = False
        for entry in entries:
            if budget["fetches"] >= max_fetches:
                logger.warning(
                    "zKill window stopped at %s ESI reads system=%s",
                    max_fetches,
                    solar_system_id,
                )
                return found
            moment = _window_entry(
                entry,
                allowlist=allowlist,
                window=(start, end),
                budget=budget,
                sleep_seconds=sleep_seconds,
            )
            if moment is None:
                continue
            killmail_time, killmail_id = moment
            if killmail_time < start:
                reached_start = True
            elif killmail_time <= end:
                found.append(killmail_id)
        if reached_start:
            break
    return found


def _window_entry(
    entry: dict,
    *,
    allowlist: frozenset[int],
    window: tuple[datetime, datetime],
    budget: dict[str, int],
    sleep_seconds: float,
) -> tuple[datetime, int] | None:
    """(time, id) of one zKill entry. A mail the feed lacks is read from
    ESI and ingested only when it falls inside ``window``."""
    killmail_id = entry.get("killmail_id")
    zkb = entry.get("zkb") or {}
    killmail_hash = zkb.get("hash")
    if not killmail_id or not killmail_hash or is_npc_kill(zkb):
        return None
    known = (
        FeedKillmail.objects.filter(killmail_id=killmail_id)
        .values_list("killmail_time", flat=True)
        .first()
    )
    if known is not None:
        return known, killmail_id
    budget["fetches"] += 1
    raw = fetch_esi_killmail(killmail_id, killmail_hash)
    if sleep_seconds > 0:
        time.sleep(sleep_seconds)
    if raw is None:
        return None
    killmail_time = parse_datetime(raw.get("killmail_time", ""))
    if killmail_time is None:
        return None
    start, end = window
    if start <= killmail_time <= end:
        upsert_feed_killmail_from_raw(
            raw, zkb_meta=zkb, allowlist=allowlist, source="report"
        )
    return killmail_time, killmail_id

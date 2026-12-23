from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

import requests
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from eveonline import esi_budget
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
# zKill's monthly listing reaches any month and returns full killmails
# (times included), 200 a page, newest first: no ESI read per mail.
ZKILL_MONTH_URL = (
    ZKILL_API_BASE + "/kills/solarSystemID/{system_id}/"
    "year/{year}/month/{month}/page/{page}/"
)
ZKILL_MONTH_MAX_PAGES = 200
# zKill asks clients for at most about one request a second.
ZKILL_MONTH_SLEEP_SECONDS = 1.0


class ZkillUnavailable(Exception):
    """zKillboard didn't answer; the kills found before it stopped are
    kept."""

    def __init__(self, url: str, found: list[int] | None = None):
        super().__init__(url)
        self.found = found or []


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
    return _mails(kills) if isinstance(kills, list) else []


def _mails(entries: list) -> list[dict]:
    """The page's mails. zKill sometimes lists a null in place of one, which
    must not end the whole walk (MINMATAR-CELERY-PR)."""
    mails = [entry for entry in entries if isinstance(entry, dict)]
    if len(mails) < len(entries):
        logger.warning(
            "zKill listed %s empty entries of %s",
            len(entries) - len(mails),
            len(entries),
        )
    return mails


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
    esi_group: str | None = None,
    month_max_pages: int = ZKILL_MONTH_MAX_PAGES,
) -> list[int]:
    """Pull one system's killmails between ``start`` and ``end`` into the
    feed and return their ids, ones the feed already held included.

    For a battle report (``campaigns/services/battle_reports.py``): the
    system need not be monitored, so the mails are kept with the system as
    the allowlist. A window inside zKill's ``pastSeconds`` reach
    (``ZKILL_MAX_PAST_SECONDS``) is read from that listing, which gives no
    times: mails the feed lacks are read from ESI to place them, at most
    ``max_fetches`` per system; with ``esi_group`` each read also spends
    that ESI budget bucket, and the walk stops (``ZkillUnavailable``) when
    it is spent. An older window is read from zKill's monthly
    listing (``_month_window``), which carries full mails. Either walk stops
    on the first page that ends before ``start``. Raises
    ``ZkillUnavailable`` when zKill doesn't answer. Run it from a task,
    never a request.
    """
    past_seconds = int((timezone.now() - start).total_seconds()) + 3600
    if past_seconds > ZKILL_MAX_PAST_SECONDS:
        return _month_window(
            solar_system_id,
            start=start,
            end=end,
            sleep_seconds=sleep_seconds,
            max_pages=month_max_pages,
        )
    return _recent_window(
        solar_system_id,
        window=(start, end),
        past_seconds=past_seconds,
        sleep_seconds=sleep_seconds,
        max_pages=max_pages,
        max_fetches=max_fetches,
        esi_group=esi_group,
    )


def _recent_window(
    solar_system_id: int,
    *,
    window: tuple[datetime, datetime],
    past_seconds: int,
    sleep_seconds: float,
    max_pages: int,
    max_fetches: int,
    esi_group: str | None = None,
) -> list[int]:
    """The window's mails from zKill's ``pastSeconds`` list, placed by ESI
    reads (``_window_entry``)."""
    start, end = window
    allowlist = frozenset({solar_system_id})
    found: list[int] = []
    budget = {"fetches": 0}
    for page in range(1, max_pages + 1):
        try:
            entries = fetch_system_kills_past_seconds(
                solar_system_id, past_seconds=past_seconds, page=page
            )
        except (requests.RequestException, ValueError) as exc:
            raise ZkillUnavailable(
                f"pastSeconds system={solar_system_id} page={page}", found
            ) from exc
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
            moment = _place(
                entry,
                found=found,
                solar_system_id=solar_system_id,
                allowlist=allowlist,
                window=(start, end),
                budget=budget,
                sleep_seconds=sleep_seconds,
                esi_group=esi_group,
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


def window_months(start: datetime, end: datetime) -> list[tuple[int, int]]:
    """(year, month) of each month the window touches, newest first."""
    months = []
    year, month = end.year, end.month
    while (year, month) >= (start.year, start.month):
        months.append((year, month))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return months


class _MonthPages:
    """One system-month of zKill's listing, fetched by page on demand."""

    def __init__(self, solar_system_id, year, month, sleep_seconds):
        self.args = (solar_system_id, year, month)
        self.sleep_seconds = sleep_seconds
        self.pages: dict[int, list[dict]] = {}

    def get(self, page: int) -> list[dict]:
        if page in self.pages:
            return self.pages[page]
        system_id, year, month = self.args
        url = ZKILL_MONTH_URL.format(
            system_id=system_id, year=year, month=month, page=page
        )
        try:
            response = zkill_get(url)
            response.raise_for_status()
            entries = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise ZkillUnavailable(url) from exc
        if self.sleep_seconds > 0:
            time.sleep(max(self.sleep_seconds, ZKILL_MONTH_SLEEP_SECONDS))
        # zKill answers a refusal or throttle with an object, not a list.
        if not isinstance(entries, list):
            raise ZkillUnavailable(url)
        self.pages[page] = _mails(entries)
        return self.pages[page]


def _oldest(entries: list[dict]) -> datetime | None:
    times = [
        parse_datetime(entry.get("killmail_time") or "") for entry in entries
    ]
    return min((t for t in times if t is not None), default=None)


def _after(entries: list[dict], end: datetime) -> bool:
    """True when the whole page is after ``end``."""
    oldest = _oldest(entries)
    return bool(entries) and oldest is not None and oldest > end


def _first_page(pages: _MonthPages, end: datetime, max_pages: int) -> int:
    """The first page that isn't wholly after ``end``. Pages are newest
    first, so gallop (1, 2, 4, ...) then halve: a fight early in a busy
    month costs a few calls, not every page after it."""
    after, page = 0, 1
    while _after(pages.get(page), end):
        after = page
        if page >= max_pages:
            raise ZkillUnavailable(f"over {max_pages} pages {pages.args}")
        page = min(page * 2, max_pages)
    while page - after > 1:
        middle = (after + page) // 2
        if _after(pages.get(middle), end):
            after = middle
        else:
            page = middle
    return page


def _month_window(
    solar_system_id: int,
    *,
    start: datetime,
    end: datetime,
    sleep_seconds: float,
    max_pages: int = ZKILL_MONTH_MAX_PAGES,
) -> list[int]:
    """The window's mails from zKill's monthly listing. Each month is read
    from the first page that reaches ``end`` (``_first_page``) until a page
    ends before ``start``; the listing carries each mail's time, so no ESI
    reads. Raises ``ZkillUnavailable`` with what it found when zKill
    doesn't answer or the month is longer than ``max_pages``."""
    allowlist = frozenset({solar_system_id})
    found: list[int] = []
    try:
        for year, month in window_months(start, end):
            pages = _MonthPages(solar_system_id, year, month, sleep_seconds)
            page = _first_page(pages, end, max_pages)
            while True:
                entries = pages.get(page)
                if not entries:
                    break
                for entry in entries:
                    killmail_time = parse_datetime(
                        entry.get("killmail_time") or ""
                    )
                    if (
                        killmail_time is not None
                        and start <= killmail_time <= end
                        and _keep_listed(entry, allowlist)
                    ):
                        found.append(entry["killmail_id"])
                oldest = _oldest(entries)
                if oldest is not None and oldest < start:
                    break
                if page >= max_pages:
                    raise ZkillUnavailable(
                        f"over {max_pages} pages {pages.args}"
                    )
                page += 1
    except ZkillUnavailable as exc:
        exc.found = found + exc.found
        raise
    return found


def _keep_listed(entry: dict, allowlist: frozenset[int]) -> bool:
    """Store one full mail from a zKill listing. False for NPC kills and
    mails the feed can't keep."""
    zkb = entry.get("zkb") or {}
    if not entry.get("killmail_id") or not zkb.get("hash"):
        return False
    if is_npc_kill(zkb):
        return False
    if FeedKillmail.objects.filter(killmail_id=entry["killmail_id"]).exists():
        return True
    raw = {key: value for key, value in entry.items() if key != "zkb"}
    stored = upsert_feed_killmail_from_raw(
        raw, zkb_meta=zkb, allowlist=allowlist, source="report"
    )
    return stored is not None


def _place(entry: dict, *, found: list[int], solar_system_id: int, **kwargs):
    """``_window_entry``, its failures raised as ``ZkillUnavailable``
    carrying the ids found so far."""
    try:
        return _window_entry(entry, **kwargs)
    except _EsiBudgetSpent as exc:
        raise ZkillUnavailable(
            f"ESI {exc} budget spent system={solar_system_id}", found
        ) from exc
    except (requests.RequestException, ValueError) as exc:
        # ValueError: ESI answered 2xx with a body that isn't JSON.
        raise ZkillUnavailable(
            f"ESI killmail {entry.get('killmail_id')}", found
        ) from exc


class _EsiBudgetSpent(Exception):
    """The ESI bucket a window walk spends from is empty."""


def _window_entry(
    entry: dict,
    *,
    allowlist: frozenset[int],
    window: tuple[datetime, datetime],
    budget: dict[str, int],
    sleep_seconds: float,
    esi_group: str | None = None,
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
    if esi_group:
        if not esi_budget.can_spend(esi_group):
            raise _EsiBudgetSpent(esi_group)
        esi_budget.spend(esi_group)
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

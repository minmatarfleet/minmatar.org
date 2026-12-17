"""Build a battle report's killmail snapshot. Runs in
``battlereports.tasks.build_battle_report``, never in a request: it calls
zKillboard and ESI.

1. Each fight's systems and window, and a link's window, are pulled from
   zKillboard into the feed (``backfill_system_window``), then read back as
   snapshot rows.
2. Killmail ids the feed lacks are looked up on zKillboard for their hash,
   read from ESI and added to the feed.
3. Rows from the previous build that the feed has since purged are kept, so
   a rebuild never loses mails.
4. Pilot, group, ship and system names are resolved once and stored.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime

import requests
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from eveuniverse.models import EveSolarSystem

from battlereports.models import BattleReport, BattleReportStatus
from eveonline import esi_budget
from campaigns.services.battle_reports import (
    BRTOOLS,
    read_brtools_preview,
    related_window,
)
from feed.helpers.ingest import upsert_feed_killmail_from_raw
from feed.helpers.killmail_classify import is_npc_kill
from feed.helpers.zkill_backfill import (
    ZkillUnavailable,
    backfill_system_window,
)
from feed.helpers.zkill_client import (
    ZKILL_API_BASE,
    fetch_esi_killmail,
    zkill_get,
)
from fleets.helpers.fights.battle import (
    feed_killmails,
    feed_window,
    resolve_battle_names,
)

logger = logging.getLogger(__name__)

ZKILL_KILL_URL = ZKILL_API_BASE + "/killID/{killmail_id}/"
# Limits per build, so the worst build takes minutes and a small share of
# the ESI killmail bucket (docs/architecture/external-limits.md):
# - ESI reads placing mails in a recent window, per system;
MAX_WINDOW_FETCHES = 60
# - pasted ids the feed lacks (a zKill call and an ESI read each);
MAX_ID_FETCHES = 200
# - zKill monthly listing pages per system-month, for windows older than
#   zKill's pastSeconds reach (1 s each);
MAX_MONTH_PAGES = 30
# - rows stored; past this the report is marked incomplete.
MAX_ROWS = 3000
# Seconds between zKill /killID/ calls, like the other zKill walks.
ZKILL_ID_SLEEP = 1.0
ESI_GROUP = "killmail"

NO_LINK_WINDOW = (
    "We couldn't read the systems and time from that link. "
    "Build the report from systems and times instead."
)
NO_KILLMAILS = "No killmails in these systems and times."
BUILD_FAILED = "The build failed. Try a rebuild."
BUILD_FIELDS = [
    "killmails",
    "names",
    "incomplete",
    "status",
    "error",
    "built_at",
    "killmail_count",
    "isk_destroyed",
    "started_at",
    "system_ids",
    "updated_at",
]


def _windows(
    report: BattleReport,
) -> list[tuple[list[int], datetime, datetime]]:
    sources = report.sources or {}
    windows = [
        (
            fight["systems"],
            parse_datetime(fight["start"]),
            parse_datetime(fight["end"]),
        )
        for fight in sources.get("fights") or []
    ]
    url = sources.get("url")
    if url:
        window = related_window(url) or (
            read_brtools_preview(url) if BRTOOLS.match(url) else None
        )
        if window is None:
            raise LookupError(NO_LINK_WINDOW)
        windows.append((window.system_ids, window.start, window.end))
    return windows


def _pull_windows(windows, *, sleep_seconds: float) -> tuple[list[dict], bool]:
    rows: list[dict] = []
    complete = True
    for systems, start, end in windows:
        for system_id in systems:
            try:
                backfill_system_window(
                    system_id,
                    start=start,
                    end=end,
                    sleep_seconds=sleep_seconds,
                    max_fetches=MAX_WINDOW_FETCHES,
                    esi_group=ESI_GROUP,
                    month_max_pages=MAX_MONTH_PAGES,
                )
            except ZkillUnavailable as exc:
                logger.warning("Battle report zKill unavailable: %s", exc)
                complete = False
            except Exception:  # pylint: disable=broad-exception-caught
                # The walk only adds mails the feed lacks: one system's
                # failure (a bad ESI body, a deadlock storing a mail) must
                # not fail the report. It builds from the feed, marked
                # incomplete, and Sentry still gets the error.
                logger.exception(
                    "Battle report zKill walk failed for system %s", system_id
                )
                complete = False
        rows += feed_window(systems, start, end)
    return rows, complete


def _import_killmail(killmail_id: int) -> bool:
    """Add one killmail the feed lacks: its hash from zKillboard, the mail
    from ESI. False when either doesn't have it."""
    response = zkill_get(ZKILL_KILL_URL.format(killmail_id=killmail_id))
    response.raise_for_status()
    entries = response.json() or []
    entry = entries[0] if isinstance(entries, list) and entries else None
    zkb = (entry or {}).get("zkb") or {}
    if not zkb.get("hash") or is_npc_kill(zkb):
        return False
    esi_budget.spend(ESI_GROUP)
    raw = fetch_esi_killmail(killmail_id, zkb["hash"])
    if raw is None:
        return False
    return (
        upsert_feed_killmail_from_raw(
            raw,
            zkb_meta=zkb,
            allowlist=frozenset({raw.get("solar_system_id")}),
            source="report",
        )
        is not None
    )


def _pull_ids(
    ids: list[int], *, sleep_seconds: float
) -> tuple[list[dict], bool]:
    if not ids:
        return [], True
    rows = feed_killmails(ids)
    missing = [i for i in ids if i not in {row["id"] for row in rows}]
    complete = len(missing) <= MAX_ID_FETCHES
    added = []
    for index, killmail_id in enumerate(missing[:MAX_ID_FETCHES]):
        if not esi_budget.can_spend(ESI_GROUP):
            logger.warning("Battle report: ESI killmail budget spent")
            complete = False
            break
        if index and sleep_seconds:
            time.sleep(max(sleep_seconds, ZKILL_ID_SLEEP))
        try:
            if _import_killmail(killmail_id):
                added.append(killmail_id)
        except (requests.RequestException, ValueError, RuntimeError) as exc:
            # One bad mail must not drop the rest: the report is marked
            # incomplete and a rebuild tries it again.
            logger.warning("Battle report killmail %s: %s", killmail_id, exc)
            complete = False
    return rows + feed_killmails(added), complete


def _system_names(rows: list[dict]) -> dict[str, str]:
    ids = {row["system"] for row in rows}
    return {
        str(system_id): name
        for system_id, name in EveSolarSystem.objects.filter(
            id__in=ids
        ).values_list("id", "name")
    }


def collect(report: BattleReport, *, sleep_seconds: float = 0.25):
    """The report's snapshot rows and whether zKillboard gave them all."""
    window_rows, windows_complete = _pull_windows(
        _windows(report), sleep_seconds=sleep_seconds
    )
    id_rows, ids_complete = _pull_ids(
        (report.sources or {}).get("killmail_ids") or [],
        sleep_seconds=sleep_seconds,
    )
    by_id = {row["id"]: row for row in report.killmails or []}
    by_id.update({row["id"]: row for row in window_rows + id_rows})
    rows = sorted(by_id.values(), key=lambda r: (r["t"], r["id"]))
    complete = windows_complete and ids_complete and len(rows) <= MAX_ROWS
    return rows[:MAX_ROWS], complete


def build(report: BattleReport, *, sleep_seconds: float = 0.25) -> str:
    """Collect, name and store the snapshot. Returns the new status."""
    try:
        rows, complete = collect(report, sleep_seconds=sleep_seconds)
    except LookupError as error:
        return _fail(report, str(error))
    if not rows:
        return _fail(
            report,
            (
                NO_KILLMAILS
                if complete
                else "zKillboard didn't answer. Try again."
            ),
        )
    names = resolve_battle_names(rows, report.names, None)
    names["systems"] = _system_names(rows)
    report.killmails = rows
    report.names = names
    report.incomplete = not complete
    report.status = BattleReportStatus.READY
    report.error = ""
    report.built_at = timezone.now()
    report.killmail_count = len(rows)
    report.isk_destroyed = sum(row["isk"] or 0 for row in rows)
    report.started_at = parse_datetime(rows[0]["t"])
    report.system_ids = sorted({row["system"] for row in rows})
    # Only the build's own fields: the creator may edit the title or the
    # sides while it runs.
    report.save(update_fields=BUILD_FIELDS)
    name_campaign_sides(report)
    return report.status


def fail(report: BattleReport, message: str = BUILD_FAILED) -> str:
    """Mark the report failed, so it never sits in Building forever."""
    return _fail(report, message)


def _fail(report: BattleReport, message: str) -> str:
    report.status = BattleReportStatus.FAILED
    report.error = message
    report.save(update_fields=["status", "error", "updated_at"])
    return report.status


def name_campaign_sides(report: BattleReport) -> None:
    """A campaign battle's report names its sides from the campaign's
    parties. A failure leaves the built report on its automatic sides."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services.battle_report_link import name_sides

    try:
        name_sides(report)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Battle report %s: naming its sides failed", report.id
        )

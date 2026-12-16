"""Battle reports a coordinator adds to a campaign.

A report is a link: a br.evetools battle report, or a zKillboard
"related" page. Its kills are pulled from zKillboard into the feed
(``feed.helpers.zkill_backfill.backfill_system_window``) and recorded for
the campaign through the report's battle, so they count toward the war even
outside the campaign's systems or dates. Only the systems an ally fought in
stay on the battle (``battles.drop_systems_without_allies``).

- A zKillboard related link names its system and hour in the URL.
- br.evetools has no published API. Its report page carries the systems and
  start time in its preview (the ``og:title`` Discord shows), which
  ``read_brtools_preview`` reads. When that fails the battle waits for its
  zKillboard related link (``BattleReportStatus.NEEDS_LINK``).

The import runs in ``tasks.import_campaign_battle_report``, never in a
request: it calls zKillboard and ESI.
"""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone as dt_timezone

import requests
from django.db import transaction

from campaigns.models import (
    BattleReportStatus,
    BattleSource,
    Campaign,
    CampaignBattle,
)
from campaigns.services import battles
from eveuniverse.models import EveSolarSystem
from feed.constants import R2Z2_USER_AGENT
from feed.helpers.zkill_backfill import (
    ZkillUnavailable,
    backfill_system_window,
)
from feed.helpers.zkill_client import fetch_esi_killmail
from feed.models import FeedKillmail

logger = logging.getLogger(__name__)

ZKILL_RELATED = re.compile(
    r"^https?://(?:www\.)?zkillboard\.com/related/(\d+)/(\d{12})/?(?:[?#].*)?$"
)
BRTOOLS = re.compile(
    r"^https?://br\.evetools\.org/br/([0-9a-f]{24})/?(?:[?#].*)?$", re.I
)
OG_TITLE = re.compile(
    r"<meta[^>]+property=[\"']og:title[\"'][^>]+content=[\"']([^\"']*)[\"']",
    re.I,
)
TITLE = re.compile(r"<title>([^<]*)</title>", re.I)
# "KBP7-G (Providence), XHQ-7V (Providence)" then "2026-11-30 18:23"
PREVIEW_SYSTEM = re.compile(r"([^,(]+?)\s*\([^)]*\)")
PREVIEW_TIME = re.compile(r"(\d{4}-\d{2}-\d{2})\s+(\d{2}):(\d{2})")

PREVIEW_TIMEOUT = 15
# A related page covers the hour around its time; a br.evetools time is
# its first kill.
RELATED_BEFORE = timedelta(hours=1)
RELATED_AFTER = timedelta(hours=1)
BRTOOLS_BEFORE = timedelta(minutes=15)
BRTOOLS_AFTER = timedelta(minutes=90)


class ReportError(ValueError):
    """A link this feature can't use; the message is for the coordinator."""


@dataclass(frozen=True)
class ReportWindow:
    system_ids: list[int]
    start: datetime
    end: datetime


def check_url(url: str) -> str:
    """The cleaned link, or ``ReportError``."""
    url = (url or "").strip()
    if ZKILL_RELATED.match(url) or BRTOOLS.match(url):
        return url
    raise ReportError("Paste a br.evetools or zKillboard related link.")


def related_window(url: str) -> ReportWindow | None:
    match = ZKILL_RELATED.match(url)
    if not match:
        return None
    moment = datetime.strptime(match.group(2), "%Y%m%d%H%M").replace(
        tzinfo=dt_timezone.utc
    )
    return ReportWindow(
        [int(match.group(1))], moment - RELATED_BEFORE, moment + RELATED_AFTER
    )


def parse_preview(text: str) -> ReportWindow | None:
    """Systems and start time from a br.evetools preview title."""
    text = html.unescape(text or "")
    moment = PREVIEW_TIME.search(text)
    names = [name.strip() for name in PREVIEW_SYSTEM.findall(text)]
    if not moment or not names:
        return None
    ids = dict(
        EveSolarSystem.objects.filter(name__in=names).values_list("name", "id")
    )
    system_ids = [ids[name] for name in names if name in ids]
    if not system_ids:
        return None
    start = datetime.strptime(
        f"{moment.group(1)} {moment.group(2)}:{moment.group(3)}",
        "%Y-%m-%d %H:%M",
    ).replace(tzinfo=dt_timezone.utc)
    return ReportWindow(
        system_ids, start - BRTOOLS_BEFORE, start + BRTOOLS_AFTER
    )


def read_brtools_preview(url: str) -> ReportWindow | None:
    """The report's systems and time from its page preview, or None."""
    try:
        response = requests.get(
            url,
            headers={"User-Agent": R2Z2_USER_AGENT, "Accept": "text/html"},
            timeout=PREVIEW_TIMEOUT,
        )
    except requests.RequestException as exc:
        logger.info("Battle report preview failed for %s: %s", url, exc)
        return None
    if response.status_code != 200:
        logger.info(
            "Battle report preview %s answered %s", url, response.status_code
        )
        return None
    page = response.text or ""
    match = OG_TITLE.search(page) or TITLE.search(page)
    return parse_preview(match.group(1)) if match else None


def add_report(campaign: Campaign, url: str, user) -> CampaignBattle:
    """Add a report and queue its import. Adding the same link again
    queues it again."""
    url = check_url(url)
    battle, _ = CampaignBattle.objects.update_or_create(
        campaign=campaign,
        report_url=url,
        defaults={
            "source": BattleSource.REPORT,
            "report_status": BattleReportStatus.PENDING,
            "added_by": user,
        },
    )
    # pylint: disable-next=import-outside-toplevel
    from campaigns.tasks import import_campaign_battle_report

    transaction.on_commit(
        lambda: import_campaign_battle_report.delay(battle.id)
    )
    return battle


def import_report(
    battle: CampaignBattle, *, sleep_seconds: float = 0.25
) -> str:
    """Pull the report's kills and count them. Returns the new status."""
    url = battle.report_url
    window = related_window(url) or (
        read_brtools_preview(url) if BRTOOLS.match(url) else None
    )
    if window is None:
        battle.report_status = BattleReportStatus.NEEDS_LINK
        battle.save(update_fields=["report_status", "updated_at"])
        return battle.report_status

    killmail_ids: list[int] = []
    unavailable = False
    for system_id in window.system_ids:
        try:
            killmail_ids += backfill_system_window(
                system_id,
                start=window.start,
                end=window.end,
                sleep_seconds=sleep_seconds,
            )
        except ZkillUnavailable as exc:
            logger.warning(
                "Battle report %s: zKill unavailable %s", battle.id, exc
            )
            killmail_ids += exc.found
            unavailable = True

    sides = battles.Sides(battle.campaign)
    for feed_killmail in FeedKillmail.objects.filter(
        killmail_id__in=killmail_ids
    ):
        battles.record_feed_killmail(
            battle.campaign, feed_killmail, sides=sides, battle=battle
        )
    # Mails the campaign held before, recorded without who stood where:
    # read them now (the feed, else ESI by hash), or the sides stay 0 v 0.
    battles.backfill_participants(
        battle.campaign, fetch_esi=fetch_esi_killmail, battle=battle
    )
    battles.drop_systems_without_allies(battle)
    battles.refresh_battle(battle)
    battles.queue_missing_systems(battle.system_ids or window.system_ids)
    if battle.killmail_count == 0:
        battle.started_at = battle.started_at or window.start
        battle.system_ids = battle.system_ids or window.system_ids
        battle.solar_system_id = battle.solar_system_id or window.system_ids[0]
    # A system zKill didn't answer for may hold more kills: say so, even
    # when the others brought some in, so the coordinator retries.
    if unavailable:
        battle.report_status = BattleReportStatus.UNAVAILABLE
    elif killmail_ids:
        battle.report_status = BattleReportStatus.IMPORTED
    else:
        battle.report_status = BattleReportStatus.FAILED
    battle.save()
    return battle.report_status


def remove_report(battle: CampaignBattle) -> None:
    """Take a report off. The kills only it brought in stop counting; the
    rest go back to the feed battles around them."""
    campaign = battle.campaign
    started_at = battle.started_at
    battle.killmails.filter(from_report=True).delete()
    battle.killmails.update(battle=None)
    battle.delete()
    if started_at is not None:
        # Only the report's own stretch: this runs in a request.
        battles.rebuild_feed_battles(
            campaign, since=started_at - battles.BATTLE_GAP
        )

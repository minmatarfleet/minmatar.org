"""The deployments pilots get a stamp for, and who fought in them.

A campaign in the database brings its own dates and area. The older ones were
only ever pages on the website, so theirs are written here. A deployment needs
stamp art, so a new campaign is added to ``CAMPAIGN_STAMPS`` once its art is
drawn.

**Days fought** is one count, used by the stamps, their ranking and the Ever
Present award: campaign days (they roll over at 11:00 EVE) with a kill, a loss
or a fleet in the area, over all of a pilot's characters, whether or not they
enlisted. A campaign page's "active days" is another number: it also counts
plexing, and only for enlisted pilots.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from datetime import timezone as datetime_timezone

from django.contrib.auth.models import User
from django.db.models import F
from django.utils import timezone

from achievements.constants import FLEET_IN_AREA_SHARE, OUR_ALLIANCE_IDS
from campaigns.helpers import campaign_day
from campaigns.models import (
    AreaScope,
    Campaign,
    CampaignArea,
    CampaignStatus,
)
from campaigns.services.areas import systems_in_area
from campaigns.services.kill_scope import area_system_ids
from eveonline.helpers.characters.identity import owner_user_ids
from eveonline.models import EveCharacterKillmail, EveCharacterKillmailAttacker
from fleets.helpers.metrics import led_fleets
from fleets.models import EveFleetInstanceMember

logger = logging.getLogger(__name__)

# Campaign slug -> the stamp drawn for it.
CAMPAIGN_STAMPS = {
    "second-providence-war": "providence-2nd-war",
    "aldodan-yc128": "aldodan-yc128",
}
STAMPED_STATUSES = (
    CampaignStatus.ACTIVE,
    CampaignStatus.PAUSED,
    CampaignStatus.COMPLETED,
    CampaignStatus.ARCHIVED,
)


@dataclass(frozen=True)
class Deployment:
    code: str
    name: str
    start: datetime
    end: datetime
    path: str
    regions: tuple[int, ...] = ()
    systems: tuple[int, ...] = ()
    campaign: Campaign | None = field(default=None, compare=False)

    @property
    def is_current(self) -> bool:
        return self.start <= timezone.now() < self.end

    @property
    def days(self) -> int:
        """Campaign days so far, or in all once it is over."""
        last = min(timezone.now(), self.end - timedelta(seconds=1))
        return max((campaign_day(last) - campaign_day(self.start)).days + 1, 0)

    def system_ids(self) -> set[int]:
        ids = set(self.systems)
        for region_id in self.regions:
            ids |= systems_in_area(
                CampaignArea(scope=AreaScope.REGION, region_id=region_id)
            )
        if self.campaign:
            # Retired systems too: what was fought there still counts.
            ids |= set(
                self.campaign.systems.values_list("solar_system_id", flat=True)
            )
            ids |= set(
                self.campaign.structures.values_list(
                    "solar_system_id", flat=True
                )
            )
            ids |= area_system_ids(self.campaign)
        return {system_id for system_id in ids if system_id}


def _utc(year: int, month: int, day: int) -> datetime:
    """Downtime on that date, when a campaign day begins."""
    return datetime(year, month, day, 11, tzinfo=datetime_timezone.utc)


# Dates and areas as on each campaign's page (frontend src/data/campaigns/).
WRITTEN_DEPLOYMENTS = (
    Deployment(
        code="siege-of-auga",
        name="Siege of Auga",
        start=_utc(2026, 7, 12),
        end=_utc(2026, 7, 19),
        path="/alliance/campaigns/auga-yc128/",
        systems=(30002542,),
    ),
    Deployment(
        code="etherium-reach",
        name="Etherium Reach",
        start=_utc(2025, 11, 1),
        end=_utc(2026, 7, 1),
        path="/alliance/campaigns/etherium-reach/",
        # Etherium Reach, The Kalevala Expanse, The Spire, Perrigen Falls
        regions=(10000027, 10000034, 10000018, 10000066),
    ),
    Deployment(
        code="providence-1st-war",
        name="First Providence War",
        start=_utc(2024, 1, 1),
        end=_utc(2025, 4, 1),
        path="/alliance/campaigns/providence/",
        regions=(10000047,),
    ),
    Deployment(
        code="scalding-pass",
        name="Scalding Pass",
        start=_utc(2024, 2, 1),
        end=_utc(2024, 5, 28),
        path="/alliance/campaigns/scalding-pass/",
        regions=(10000008,),
    ),
)


def deployment_for_campaign(campaign: Campaign) -> Deployment:
    return Deployment(
        code=CAMPAIGN_STAMPS.get(campaign.slug, campaign.slug),
        name=campaign.name,
        start=campaign.start_at,
        end=campaign.end_at,
        path=f"/campaigns/{campaign.slug}/",
        campaign=campaign,
    )


def all_deployments() -> list[Deployment]:
    """Every deployment with a stamp, newest first. An undisclosed campaign
    is never one: its stamp would give it away."""
    campaigns = Campaign.objects.filter(
        slug__in=CAMPAIGN_STAMPS,
        status__in=STAMPED_STATUSES,
        undisclosed=False,
    )
    deployments = [deployment_for_campaign(campaign) for campaign in campaigns]
    deployments += WRITTEN_DEPLOYMENTS
    return sorted(deployments, key=lambda row: row.start, reverse=True)


@dataclass
class PilotPart:
    days: set[date] = field(default_factory=set)
    fleets: set[int] = field(default_factory=set)
    kills: set[int] = field(default_factory=set)


def _count_killmails(deployment, system_ids, part_for) -> None:
    window = {
        "solar_system_id__in": system_ids,
        "killmail_time__gte": deployment.start,
        "killmail_time__lt": deployment.end,
    }
    kills = list(
        EveCharacterKillmailAttacker.objects.filter(
            alliance_id__in=OUR_ALLIANCE_IDS,
            character_id__isnull=False,
            **{f"killmail__{key}": value for key, value in window.items()},
        )
        .exclude(character_id=F("killmail__victim_character_id"))
        .values_list(
            "character_id", "killmail__killmail_id", "killmail__killmail_time"
        )
    )
    losses = list(
        EveCharacterKillmail.objects.filter(
            victim_alliance_id__in=OUR_ALLIANCE_IDS,
            victim_character_id__isnull=False,
            **window,
        ).values_list("victim_character_id", "killmail_time")
    )
    owners = owner_user_ids(
        {row[0] for row in kills} | {row[0] for row in losses}
    )
    for character_id, killmail_id, at in kills:
        if character_id in owners:
            part = part_for(owners[character_id])
            part.days.add(campaign_day(at))
            part.kills.add(killmail_id)
    for character_id, at in losses:
        if character_id in owners:
            part_for(owners[character_id]).days.add(campaign_day(at))


def _count_fleets(deployment, system_ids, part_for) -> int:
    """Credit everyone in the fleets flown there. Returns how many were."""
    fleets = {
        fleet_id: (campaign_id, start_time)
        for fleet_id, campaign_id, start_time in led_fleets(
            deployment.start,
            min(deployment.end, timezone.now()),
            include_campaign=True,
        ).values_list("id", "campaign_id", "start_time")
    }
    crews: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for (
        fleet_id,
        character_id,
        system_id,
    ) in EveFleetInstanceMember.objects.filter(
        eve_fleet_instance__eve_fleet_id__in=fleets
    ).values_list(
        "eve_fleet_instance__eve_fleet_id",
        "character_id",
        "solar_system_id",
    ):
        crews[fleet_id].append((character_id, system_id))

    campaign_id = deployment.campaign.id if deployment.campaign else None
    there = {}
    for fleet_id, crew in crews.items():
        in_area = sum(1 for _, system_id in crew if system_id in system_ids)
        linked = campaign_id and fleets[fleet_id][0] == campaign_id
        if linked or in_area / len(crew) >= FLEET_IN_AREA_SHARE:
            there[fleet_id] = {character_id for character_id, _ in crew}

    owners = owner_user_ids(set().union(*there.values()))
    for fleet_id, character_ids in there.items():
        for character_id in character_ids:
            if character_id in owners:
                part = part_for(owners[character_id])
                part.fleets.add(fleet_id)
                part.days.add(campaign_day(fleets[fleet_id][1]))
    return len(there)


def deployment_parts(
    deployment: Deployment,
) -> tuple[list[tuple[int, PilotPart]], int] | None:
    """``([(user_id, part), ...], fleets)``, most days first; None when the
    area can't be worked out, so a refresh keeps what it has."""
    system_ids = deployment.system_ids()
    if not system_ids:
        logger.warning("Deployment %s has no systems", deployment.code)
        return None
    parts: dict[int, PilotPart] = {}

    def part_for(user_id: int) -> PilotPart:
        return parts.setdefault(user_id, PilotPart())

    _count_killmails(deployment, system_ids, part_for)
    fleets = _count_fleets(deployment, system_ids, part_for)
    ranked = sorted(
        parts.items(),
        key=lambda row: (
            -len(row[1].days),
            -len(row[1].fleets),
            -len(row[1].kills),
            row[0],
        ),
    )
    return ranked, fleets


class AreaUnknown(Exception):
    """The campaign's systems can't be worked out right now."""


def most_days_fought(campaign: Campaign) -> tuple[int, int] | None:
    """``(user_id, days)`` of the pilot who fought on the most days, or None
    when nobody did."""
    result = deployment_parts(deployment_for_campaign(campaign))
    if result is None:
        raise AreaUnknown(campaign.slug)
    active = User.objects.filter(is_active=True)
    for user_id, part in result[0]:
        if active.filter(id=user_id).exists():
            return user_id, len(part.days)
    return None

"""A campaign's deployment theater in the feed.

A scheduled, active or paused campaign deploys to its systems, the systems
holding its structures, and every system in its constellation and region
areas. ``sync_deployment`` keeps ``feed.FeedDeploymentSystem`` matching that
set and has the feed ingest those systems; systems added only for a
deployment are not Home (``FeedMonitoredSystem.is_home``), so their fleets
and capitals stay out of the alliance channels and the public feed.

Alerts for a deployment system go to the campaign's coordination intel
channel only, never to coordinators' linked servers. Capital alerts also
need a staging system: they cover kills within ``capital_watch_light_years``
of it (``feed.helpers.theaters``).
"""

from __future__ import annotations

import logging

from campaigns.models import COUNTING_STATUSES, Campaign
from campaigns.services import discord_posts
from campaigns.services.areas import systems_in_area
from eveuniverse.models import EveSolarSystem
from feed.helpers.monitored_systems import invalidate_monitored_systems_cache
from feed.helpers.theaters import Theater, campaign_scope
from feed.models import FeedDeploymentSystem, FeedMonitoredSystem

logger = logging.getLogger(__name__)

DEPLOYMENT_STATUSES = COUNTING_STATUSES


def deployment_system_ids(campaign: Campaign) -> set[int]:
    """Every system in the campaign's theater, whatever its features."""
    if campaign.status not in DEPLOYMENT_STATUSES:
        return set()
    ids = set(campaign.system_ids())
    ids |= set(campaign.structures.values_list("solar_system_id", flat=True))
    for area in campaign.areas.all():
        ids |= systems_in_area(area)
    return {int(system_id) for system_id in ids if system_id}


def _monitor(system_ids: set[int]) -> None:
    """Have the feed ingest these systems. New rows are deployment-only."""
    if not system_ids:
        return
    rows = {
        row.solar_system_id: row
        for row in FeedMonitoredSystem.objects.filter(
            solar_system_id__in=system_ids
        )
    }
    FeedMonitoredSystem.objects.filter(
        solar_system_id__in=system_ids,
        is_active=False,
        source=FeedMonitoredSystem.Source.CAMPAIGN,
        is_home=False,
    ).update(is_active=True)
    missing = system_ids - set(rows)
    if missing:
        names = dict(
            EveSolarSystem.objects.filter(id__in=missing).values_list(
                "id", "name"
            )
        )
        FeedMonitoredSystem.objects.bulk_create(
            [
                FeedMonitoredSystem(
                    solar_system_id=system_id,
                    name=names.get(system_id) or str(system_id),
                    source=FeedMonitoredSystem.Source.CAMPAIGN,
                    is_active=True,
                    is_home=False,
                )
                for system_id in sorted(missing)
            ],
            ignore_conflicts=True,
        )


def _unmonitor(system_ids: set[int]) -> None:
    """Stop ingesting systems no deployment or campaign still needs."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services.structures import (
        deactivate_unused_campaign_monitors,
    )

    for system_id in system_ids:
        deactivate_unused_campaign_monitors(system_id)


def sync_deployment(campaign: Campaign) -> dict:
    """Make the campaign's FeedDeploymentSystem rows match its theater."""
    wanted = deployment_system_ids(campaign)
    current = set(
        FeedDeploymentSystem.objects.filter(
            campaign_id=campaign.id
        ).values_list("solar_system_id", flat=True)
    )
    added = wanted - current
    removed = current - wanted
    if added:
        FeedDeploymentSystem.objects.bulk_create(
            [
                FeedDeploymentSystem(
                    campaign_id=campaign.id, solar_system_id=system_id
                )
                for system_id in sorted(added)
            ],
            ignore_conflicts=True,
        )
    if removed:
        FeedDeploymentSystem.objects.filter(
            campaign_id=campaign.id, solar_system_id__in=removed
        ).delete()
    _monitor(added)
    _unmonitor(removed)
    if added or removed:
        invalidate_monitored_systems_cache()
        logger.info(
            "Deployment %s: %d systems added, %d removed",
            campaign.slug,
            len(added),
            len(removed),
        )
    return {"added": len(added), "removed": len(removed)}


def sync_all_deployments() -> dict:
    """Sync every live campaign, and clear campaigns that ended or are gone."""
    totals = {"campaigns": 0, "added": 0, "removed": 0}
    live = list(Campaign.objects.filter(status__in=DEPLOYMENT_STATUSES))
    for campaign in live:
        result = sync_deployment(campaign)
        totals["campaigns"] += 1
        totals["added"] += result["added"]
        totals["removed"] += result["removed"]

    stale_ids = set(
        FeedDeploymentSystem.objects.exclude(
            campaign_id__in=[campaign.id for campaign in live]
        ).values_list("campaign_id", flat=True)
    )
    for campaign_id in stale_ids:
        rows = FeedDeploymentSystem.objects.filter(campaign_id=campaign_id)
        system_ids = set(rows.values_list("solar_system_id", flat=True))
        rows.delete()
        _unmonitor(system_ids)
        totals["removed"] += len(system_ids)
    if stale_ids:
        invalidate_monitored_systems_cache()
    return totals


def _system_name(solar_system_id: int) -> str:
    name = (
        EveSolarSystem.objects.filter(id=solar_system_id)
        .values_list("name", flat=True)
        .first()
    )
    return name or f"System {solar_system_id}"


def theaters_for_campaigns(
    campaign_ids: list[int], *, capital_watch: bool = False
) -> list[Theater]:
    """One Theater per campaign that has a coordination intel channel."""
    theaters = []
    campaigns = Campaign.objects.filter(
        id__in=campaign_ids, status__in=discord_posts.POSTING_STATUSES
    ).order_by("id")
    for campaign in campaigns:
        if capital_watch and not campaign.staging_system_id:
            continue
        channel_ids = tuple(
            destination.channel_id
            for destination in discord_posts.destinations(
                campaign, discord_posts.INTEL
            )
            if not destination.relay
        )
        if not channel_ids:
            continue
        anchor_id = campaign.staging_system_id
        theaters.append(
            Theater(
                scope=campaign_scope(campaign.id),
                campaign_id=campaign.id,
                channel_ids=channel_ids,
                anchor_system_id=int(anchor_id) if anchor_id else None,
                anchor_name=_system_name(int(anchor_id)) if anchor_id else "",
                max_light_years=(
                    float(campaign.capital_watch_light_years)
                    if anchor_id
                    else None
                ),
                campaign_name=campaign.name,
                campaign_url=discord_posts.campaign_url(campaign),
            )
        )
    return theaters

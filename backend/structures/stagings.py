"""The home staging and the deployments, and which of them a viewer may see.

A deployment linked to a campaign is for alliance members and the campaign's
members; everyone else learns only that something is deployed."""

from __future__ import annotations

from dataclasses import dataclass

from django.core.cache import cache
from django.db.models import Q

from campaigns.models import Campaign, CampaignStatus
from campaigns.services import disclosure
from eveonline.models import EveLocation

from . import locations as svc

CACHE_KEY = "structures:stagings:v2"
CACHE_SECONDS = 60

# A deployment's campaign shows on the banner while it can still be joined.
LIVE_CAMPAIGN_STATUSES = (
    CampaignStatus.SCHEDULED,
    CampaignStatus.ACTIVE,
    CampaignStatus.PAUSED,
)


def _station_types(location_ids) -> dict:
    """{station id: type id} for NPC stations eveuniverse has loaded."""
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveStation

    return dict(
        EveStation.objects.filter(id__in=list(location_ids)).values_list(
            "id", "eve_type_id"
        )
    )


def _flagged() -> list:
    """Every flagged location, whoever may see it, kept briefly."""
    rows = cache.get(CACHE_KEY)
    if rows is None:
        locations = list(
            EveLocation.objects.filter(
                Q(staging_active=True) | Q(deployment_active=True)
            )
        )
        stations = _station_types(
            loc.location_id for loc in locations if not loc.is_structure
        )
        rows = [
            {
                "location_id": loc.location_id,
                "name": loc.location_name,
                "short_name": loc.short_name,
                "solar_system_name": loc.solar_system_name,
                "type_id": loc.type_id or stations.get(loc.location_id),
                "staging": loc.staging_active,
                "deployment": loc.deployment_active,
                "campaign_id": loc.deployment_campaign_id,
            }
            for loc in locations
        ]
        cache.set(CACHE_KEY, rows, CACHE_SECONDS)
    return rows


def _in_campaign(user, campaign: Campaign) -> bool:
    """Enlisted, or one of the campaign's managers or coordinators."""
    if user is None:
        return False
    if disclosure.role(user, campaign) != disclosure.MEMBER:
        return True
    return campaign.enlistments.filter(user=user, status="active").exists()


@dataclass(frozen=True)
class ViewerStagings:
    """What one viewer may know. Rows are ``_flagged`` rows, by name."""

    home: dict | None
    # The deployments whose place the viewer may be told.
    deployments: list[dict]
    # Locations the viewer may be told something is deployed to, named or
    # not: the ones above, and a disclosed campaign's. A deployment that is
    # hidden for any other reason isn't in here.
    deployed_ids: frozenset[int]
    campaigns: list[Campaign]


def stagings_for(user) -> ViewerStagings:
    """The stagings as this user may see them; ``None`` is signed out."""
    if not getattr(user, "is_authenticated", False):
        user = None
    flagged = _flagged()
    visible = set(
        svc.visible_locations(user)
        .filter(location_id__in=[row["location_id"] for row in flagged])
        .values_list("location_id", flat=True)
    )
    alliance = user is not None and svc.can_view_alliance(user)

    campaigns = {
        campaign.id: campaign
        for campaign in Campaign.objects.filter(
            id__in={
                row["campaign_id"]
                for row in flagged
                if row["deployment"] and row["campaign_id"]
            },
            status__in=LIVE_CAMPAIGN_STATUSES,
        )
        if disclosure.sees_details(user, campaign)
    }
    members_of = {
        campaign_id
        for campaign_id, campaign in campaigns.items()
        if _in_campaign(user, campaign)
    }

    def may_see(row) -> bool:
        if not row["campaign_id"]:
            return row["location_id"] in visible
        if row["campaign_id"] in members_of:
            return True
        return alliance and row["location_id"] in visible

    rows = sorted(flagged, key=lambda row: row["name"])
    home = next(
        (
            row
            for row in rows
            if row["staging"] and row["location_id"] in visible
        ),
        None,
    )
    deployments = [
        row
        for row in rows
        if row["deployment"] and not row["staging"] and may_see(row)
    ]
    named = {row["location_id"] for row in deployments}
    return ViewerStagings(
        home=home,
        deployments=deployments,
        deployed_ids=frozenset(
            row["location_id"]
            for row in rows
            if row["deployment"]
            and not row["staging"]
            and (
                row["location_id"] in named or row["campaign_id"] in campaigns
            )
        ),
        campaigns=sorted(
            campaigns.values(), key=lambda campaign: campaign.start_at
        ),
    )


def hidden_deployment_ids(user) -> set[int]:
    """Locations we are deployed to that this user may not be told about."""
    named = {row["location_id"] for row in stagings_for(user).deployments}
    return {
        row["location_id"]
        for row in _flagged()
        if row["deployment"] and not row["staging"]
    } - named


def known_location_ids(user, location_ids) -> set[int]:
    """The ones of these locations this user may be told about."""
    ids = set(location_ids)
    if not ids:
        return ids
    stagings = stagings_for(user)
    named = {row["location_id"] for row in stagings.deployments}
    hidden = {
        row["location_id"]
        for row in _flagged()
        if row["deployment"] and not row["staging"]
    } - named
    visible = set(
        svc.visible_locations(user)
        .filter(location_id__in=ids)
        .values_list("location_id", flat=True)
    )
    return (visible - hidden) | (ids & named)

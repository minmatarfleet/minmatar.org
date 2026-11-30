"""GET /locations/stagings - the home staging and the deployments."""

from typing import List

from django.core.cache import cache
from django.db.models import Q
from ninja import Router, Schema

from authentication import AuthOptional
from campaigns.models import Campaign, CampaignStatus
from campaigns.services import disclosure
from eveonline.models import EveLocation

from .. import locations as svc

router = Router(tags=["Structure browser"])

CACHE_KEY = "structures:stagings:v2"
CACHE_SECONDS = 60

# A deployment's campaign shows on the banner while it can still be joined.
LIVE_CAMPAIGN_STATUSES = (
    CampaignStatus.SCHEDULED,
    CampaignStatus.ACTIVE,
    CampaignStatus.PAUSED,
)

PICK = ("location_id", "name", "short_name", "solar_system_name", "type_id")


class StagingLocation(Schema):
    location_id: int
    name: str
    short_name: str
    solar_system_name: str
    # The structure or station type, for its render. None when unknown.
    type_id: int | None = None


class DeploymentCampaign(Schema):
    # The path segment for /campaigns/<slug>/.
    slug: str
    name: str
    # Empty unless this viewer is in the alliance or in the campaign.
    locations: List[StagingLocation] = []


class Stagings(Schema):
    home: StagingLocation | None = None
    deployments: List[StagingLocation] = []
    campaigns: List[DeploymentCampaign] = []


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


def _pick(row) -> dict:
    return {key: row[key] for key in PICK}


@router.get(
    "/stagings",
    auth=AuthOptional(),
    response={200: Stagings},
    description=(
        "The home staging, the deployment locations this user may see, and "
        "the live campaigns the deployments serve. A deployment linked to a "
        "campaign shows only to alliance members and the campaign's members; "
        "everyone else gets the campaign without its locations."
    ),
)
def get_stagings(request):
    user = getattr(request, "user", None)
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
    return {
        "home": _pick(home) if home else None,
        "deployments": [_pick(row) for row in deployments],
        "campaigns": [
            {
                "slug": disclosure.address(campaign, user),
                "name": campaign.name,
                "locations": [
                    _pick(row)
                    for row in deployments
                    if row["campaign_id"] == campaign.id
                ],
            }
            for campaign in sorted(
                campaigns.values(), key=lambda campaign: campaign.start_at
            )
        ],
    }

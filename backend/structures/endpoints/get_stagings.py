"""GET /locations/stagings - the home staging and the deployments."""

from typing import List

from ninja import Router, Schema

from authentication import AuthOptional
from campaigns.services import disclosure

from ..stagings import stagings_for

router = Router(tags=["Structure browser"])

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
    stagings = stagings_for(user)
    return {
        "home": _pick(stagings.home) if stagings.home else None,
        "deployments": [_pick(row) for row in stagings.deployments],
        "campaigns": [
            {
                "slug": disclosure.address(campaign, user),
                "name": campaign.name,
                "locations": [
                    _pick(row)
                    for row in stagings.deployments
                    if row["campaign_id"] == campaign.id
                ],
            }
            for campaign in stagings.campaigns
        ],
    }

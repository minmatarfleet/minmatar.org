"""GET /campaign-hosts — campaigns the pilot schedules allied fleets for."""

from typing import List

from ninja import Schema

from authentication import AuthBearer

from fleets.helpers.ally_fleets import hostable_campaigns

PATH = "/campaign-hosts"
METHOD = "get"


class FleetCampaignHostResponse(Schema):
    id: int
    name: str
    slug: str
    # The alliance channel these fleets ping, if the managers picked one.
    audience_name: str | None = None
    # The campaign's art for the host card; empty: the website's default.
    cover_image_url: str = ""


ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[FleetCampaignHostResponse]},
    "description": (
        "Campaigns the pilot may schedule allied fleets for: a campaign "
        "role that edits fleets (FC) and no fleets.create. "
        "Empty for alliance FCs, who attach the campaign to an alliance "
        "fleet instead. docs/campaigns/ally-fleets.md."
    ),
}


def get_fleet_campaign_hosts(request):
    return [
        FleetCampaignHostResponse(
            id=campaign.id,
            name=campaign.name,
            slug=campaign.slug,
            audience_name=(
                campaign.ally_fleet_audience.name
                if campaign.ally_fleet_audience
                else None
            ),
            cover_image_url=campaign.cover_image_url or "",
        )
        for campaign in hostable_campaigns(request.user)
    ]

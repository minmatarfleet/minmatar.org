"""One endpoint: see the function below."""

from __future__ import annotations


from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.discord_link_helpers import links_own_server
from campaigns.services import coordination, disclosure
from discord import bot_permissions


@router.get(
    "/{slug}/discord-links",
    response={
        200: list[schemas.CampaignDiscordLinkOut],
        403: ErrorResponse,
        404: None,
    },
    auth=AuthBearer(),
)
def list_links(request, slug: str):
    """The servers this viewer may edit: all of them for managers, their
    own for Coordinators, IT and invited coordinators."""
    campaign = disclosure.campaign_or_404(request.user, slug)
    links = campaign.discord_links.select_related(
        "linked_by"
    ).prefetch_related("discord_forwarding_rules__channel")
    if not disclosure.is_manager(request.user, campaign):
        if not links_own_server(request.user, campaign):
            return 403, {"detail": "Not authorised"}
        links = links.filter(linked_by=request.user)
    administrator_on = bot_permissions.administrator_on()
    return [
        coordination.link_out(link, administrator_on=administrator_on)
        for link in links
    ]

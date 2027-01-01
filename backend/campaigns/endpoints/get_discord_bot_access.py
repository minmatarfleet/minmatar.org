"""One endpoint: see the function below."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.endpoints.base import router
from campaigns.endpoints.discord_link_helpers import (
    KINDS,
    _may_change,
    _may_link,
)
from campaigns.services import coordination, disclosure
from discord import bot_permissions
from discord.schemas import DiscordBotAccess


@router.get(
    "/{slug}/discord/bot/access",
    response={200: DiscordBotAccess, 403: ErrorResponse, 404: None},
    auth=AuthBearer(),
)
def bot_access(request, slug: str, purpose: str = "link", server: str = ""):
    """What the bot can do on one of the campaign's servers, or, without
    ``server``, what to pick from before adding it to one."""
    campaign = disclosure.campaign_or_404(request.user, slug)
    if purpose not in KINDS or not _may_link(request.user, campaign, purpose):
        return 403, {"detail": "Not authorised"}
    if not server:
        return bot_permissions.access_out(KINDS[purpose])
    if not _may_change(request.user, campaign, purpose, server):
        return 403, {"detail": "Not authorised"}
    found = coordination.server_access(
        KINDS[purpose], campaign.pk, int(server)
    )
    return found if found is not None else (404, None)

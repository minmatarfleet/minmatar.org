"""One endpoint: see the function below."""

from __future__ import annotations

from typing import Optional

from django.conf import settings

from app.errors import ErrorResponse
from discord import bot_install, bot_permissions
from discord.models import DiscordGuild
from users import connect_codes
from campaigns.services import disclosure
from campaigns.endpoints.base import router
from campaigns.endpoints.discord_link_helpers import (
    KINDS,
    PURPOSES,
    SESSION_KEY,
    _may_change,
    _may_link,
)
from campaigns.services import coordination


@router.get(
    "/{slug}/discord/bot/connect",
    response={
        400: ErrorResponse,
        401: ErrorResponse,
        403: ErrorResponse,
        404: None,
    },
    include_in_schema=False,
)
def connect_bot(
    request,
    slug: str,
    purpose: str = "link",
    code: str = "",
    allow: Optional[str] = None,
    server: str = "",
):
    """Start adding the bot to a server for this campaign, or changing what
    it may do on ``server`` (redirect)."""
    user = connect_codes.consume(request, code)
    if user is None:
        return 401, {"detail": "Unauthorized"}
    campaign = disclosure.campaign_or_404(user, slug)
    if purpose not in PURPOSES or not _may_link(user, campaign, purpose):
        return 403, {"detail": "Not authorised"}
    if not coordination.bot_configured():
        return 400, {"detail": "bot_not_configured"}
    guild = None
    if server:
        if not _may_change(user, campaign, purpose, server):
            return 403, {"detail": "Not authorised"}
        guild = DiscordGuild.objects.filter(guild_id=int(server)).first()
    return bot_install.start(
        request,
        SESSION_KEY,
        {
            "campaign_id": campaign.id,
            "user_id": user.id,
            "purpose": purpose,
        },
        redirect_uri=settings.DISCORD_CAMPAIGN_BOT_REDIRECT_URL,
        permissions=bot_permissions.install_bits(
            guild, KINDS[purpose], campaign.pk, allow
        ),
        guild_id=int(server) if server else None,
    )

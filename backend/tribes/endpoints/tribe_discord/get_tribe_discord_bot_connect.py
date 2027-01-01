"""GET /{tribe_id}/discord/bot/connect - add the bot to the tribe's server."""

from typing import Optional

from django.conf import settings
from ninja import Router

from app.errors import ErrorResponse
from users import connect_codes
from discord import bot_install, bot_permissions
from discord.guild_roles import tribe_bot_configured
from tribes.endpoints.tribe_discord.access import (
    can_manage_tribe_discord,
    load_tribe,
)

SESSION_KEY = "tribe_discord_bot"

PATH = "/{tribe_id}/discord/bot/connect"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        400: ErrorResponse,
        401: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "include_in_schema": False,
    "summary": "Start adding the bot to the tribe's Discord (redirect)",
}

router = Router(tags=["Tribes"])


def get_tribe_discord_bot_connect(
    request, tribe_id: int, code: str = "", allow: Optional[str] = None
):
    user = connect_codes.consume(request, code)
    if user is None:
        return 401, ErrorResponse(detail="Unauthorized")
    tribe = load_tribe(tribe_id)
    if tribe is None:
        return 404, ErrorResponse(detail="Tribe not found")
    if not can_manage_tribe_discord(user, tribe):
        return 403, ErrorResponse(detail="Not authorised")
    if not tribe_bot_configured():
        return 400, ErrorResponse(detail="bot_not_configured")

    guild = tribe.discord_guild
    return bot_install.start(
        request,
        SESSION_KEY,
        {"tribe_id": tribe.pk, "user_id": user.id},
        redirect_uri=settings.DISCORD_TRIBE_BOT_REDIRECT_URL,
        permissions=bot_permissions.install_bits(
            guild, bot_permissions.TRIBE, tribe.pk, allow
        ),
        guild_id=guild.guild_id if guild else None,
    )


router.get(PATH, **ROUTE_SPEC)(get_tribe_discord_bot_connect)

"""GET /corporations/{corporation_id}/discord/bot/connect - add the bot.

A browser navigation from the Settings tab (so it carries a one-time
connect code, users/connect_codes.py). Sends the CEO or director to
Discord's page for adding the bot to a server they manage.
"""

from typing import Optional

from django.conf import settings

from app.errors import ErrorResponse
from discord import bot_install, bot_permissions
from users import connect_codes
from eveonline.helpers.corporations.discord_bot import (
    bot_configured,
    is_connected,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation

# The callback checks Discord's state against this, so a callback only
# links a server for the browser that started it.
SESSION_KEY = "corporation_discord_bot"

PATH = "corporations/{corporation_id}/discord/bot/connect"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        400: ErrorResponse,
        401: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "include_in_schema": False,
    "summary": "Start adding the bot to the corporation's Discord (redirect)",
}


def get_corporation_discord_bot_connect(
    request,
    corporation_id: int,
    code: str = "",
    allow: Optional[str] = None,
):
    user = connect_codes.consume(request, code)
    if user is None:
        return 401, ErrorResponse(detail="Unauthorized")
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    if not bot_configured():
        return 400, ErrorResponse(detail="bot_not_configured")

    # Once connected, a change stays on that server.
    guild = corporation.discord_guild if is_connected(corporation) else None
    return bot_install.start(
        request,
        SESSION_KEY,
        {"corporation_id": corporation.corporation_id, "user_id": user.id},
        redirect_uri=settings.DISCORD_CORP_BOT_REDIRECT_URL,
        permissions=bot_permissions.install_bits(
            guild,
            bot_permissions.CORPORATION,
            corporation.corporation_id,
            allow,
        ),
        guild_id=guild.guild_id if guild else None,
    )

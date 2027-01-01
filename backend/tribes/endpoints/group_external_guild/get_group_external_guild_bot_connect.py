"""GET "/groups/{group_id}/external-guild/bot/connect" - add the bot to a
group's second server, or change what it may do there.

A browser navigation (so it carries a one-time connect code). Discord sends
the person back to the tribe callback, the one address our application has for
tribes; the session says it was for a group.
"""

from typing import Optional

from django.conf import settings

from app.errors import ErrorResponse
from discord import bot_install, bot_permissions
from discord.guild_roles import tribe_bot_configured
from tribes.endpoints.tribe_discord.get_tribe_discord_bot_connect import (
    SESSION_KEY,
)
from tribes.helpers.structure import can_manage_structure
from tribes.models import TribeExternalGuild, TribeGroup
from users import connect_codes

PATH = "/groups/{group_id}/external-guild/bot/connect"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        400: ErrorResponse,
        401: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "include_in_schema": False,
    "summary": "Start adding the bot to a group's second server (redirect)",
}


def get_group_external_guild_bot_connect(
    request, group_id: int, code: str = "", allow: Optional[str] = None
):
    user = connect_codes.consume(request, code)
    if user is None:
        return 401, ErrorResponse(detail="Unauthorized")
    group = TribeGroup.objects.filter(pk=group_id).first()
    if group is None:
        return 404, ErrorResponse(detail="Group not found")
    if not can_manage_structure(user):
        return 403, ErrorResponse(detail="Not authorised")
    if not tribe_bot_configured():
        return 400, ErrorResponse(detail="bot_not_configured")

    binding = (
        TribeExternalGuild.objects.filter(tribe_group=group)
        .select_related("guild")
        .first()
    )
    guild = binding.guild if binding else None
    return bot_install.start(
        request,
        SESSION_KEY,
        {"group_id": group.pk, "user_id": user.id},
        redirect_uri=settings.DISCORD_TRIBE_BOT_REDIRECT_URL,
        permissions=bot_permissions.install_bits(
            guild, bot_permissions.TRIBE_GROUP, group.pk, allow
        ),
        guild_id=guild.guild_id if guild else None,
    )

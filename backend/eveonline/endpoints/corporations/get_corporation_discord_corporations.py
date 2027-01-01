"""GET /corporations/{corporation_id}/discord/corporations - who can be added."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.guild_corporations import addable_corporations
from eveonline.endpoints.corporations.schemas import DiscordAddableCorporation
from eveonline.helpers.corporations.discord_bot import is_connected
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation

PATH = "corporations/{corporation_id}/discord/corporations"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: List[DiscordAddableCorporation],
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": (
        "Corporations this one can add to its Discord setup "
        "(CEO and directors)"
    ),
}


def get_corporation_discord_corporations(request, corporation_id: int):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    if not is_connected(corporation) or corporation.discord_guild is None:
        return 400, ErrorResponse(detail="not_connected")
    return addable_corporations(
        corporation.discord_guild, corporation, request.user
    )

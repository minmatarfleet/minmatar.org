"""POST /corporations/{corporation_id}/discord/offers/{offer_id} - answer."""

from audit.helpers import record_change
from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.guild_corporations import answer_offer
from discord.guild_roles import MappingError
from eveonline.endpoints.corporations.schemas import (
    CorporationDiscordSettings,
    DiscordOfferAnswer,
)
from eveonline.helpers.corporations.discord_bot import (
    corporation_discord_settings,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation

from manage_hub.settings_list import CORPORATION

PATH = "corporations/{corporation_id}/discord/offers/{offer_id}"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: CorporationDiscordSettings,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": (
        "Accept or decline being added to another corporation's Discord "
        "(CEO and directors)"
    ),
}


def post_corporation_discord_offer(
    request, corporation_id: int, offer_id: int, payload: DiscordOfferAnswer
):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    try:
        row = answer_offer(
            corporation, offer_id, payload.accept, request.user
        )
    except MappingError as error:
        return 400, ErrorResponse(detail=error.code)
    answer = "accepted" if payload.accept else "declined"
    record_change(
        request.user,
        f"{corporation.name}: {answer} being added to {row.guild.name}",
        screen=CORPORATION,
        corporation_id=corporation.corporation_id,
    )
    return corporation_discord_settings(corporation)

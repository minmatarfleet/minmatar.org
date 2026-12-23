"""POST /purchases/{id}/discord-action - a button on the help ticket (bot)."""

from typing import Literal

from ninja import Schema

from app.errors import ErrorResponse
from authentication import AuthBearer, is_service_account
from discord.models import DiscordUser
from industry.endpoints.loyalty.purchase_common import run_action
from industry.endpoints.loyalty.schemas import LoyaltyPurchaseResponse

PATH = "/purchases/{int:purchase_id}/discord-action"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "An LP team button on a buyer's help ticket (bot)",
    "auth": AuthBearer(),
    "response": {
        200: LoyaltyPurchaseResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
}


class LoyaltyPurchaseDiscordActionRequest(Schema):
    discord_user_id: int
    action: Literal["take", "isk_received", "sent", "cant_fill", "refund"]


def post_purchase_discord_action(
    request, purchase_id: int, payload: LoyaltyPurchaseDiscordActionRequest
):
    if not is_service_account(request.user):
        return 403, ErrorResponse(detail="Bot only.")
    actor = (
        DiscordUser.objects.select_related("user")
        .filter(id=payload.discord_user_id, user__isnull=False)
        .first()
    )
    if actor is None:
        return 403, ErrorResponse(detail="Sign in to my.minmatar.org first.")
    status, response = run_action(actor.user, purchase_id, payload.action)
    if status == 403:
        return 403, ErrorResponse(detail="Only the LP team can do that.")
    return status, response

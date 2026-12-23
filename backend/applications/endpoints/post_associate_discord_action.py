"""POST "/associates/requests/{request_id}/discord-action" - a button on the
help ticket (bot)."""

from typing import Literal, Optional

from ninja import Schema

from app.errors import ErrorResponse
from applications.endpoints.associate_access import run_action
from applications.endpoints.associate_schemas import (
    AssociateRequestResponse,
    FixReason,
)
from authentication import AuthBearer, is_service_account
from discord.models import DiscordUser

PATH = "/associates/requests/{int:request_id}/discord-action"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "A staff button on an Associates help ticket (bot)",
    "response": {
        200: AssociateRequestResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
}


class AssociateDiscordActionRequest(Schema):
    discord_user_id: int
    action: Literal["accept", "send_back"]
    reason: Optional[FixReason] = None
    note: str = ""


def post_associate_discord_action(
    request, request_id: int, payload: AssociateDiscordActionRequest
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
    return run_action(
        actor.user,
        request_id,
        payload.action,
        payload.reason or "",
        payload.note,
    )

"""POST /corporations/{corporation_id}/discord/invites - have the bot DM
the picked members a link to the corporation's Discord (#3639)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    CorporationDiscordInviteSkip,
    CorporationDiscordInvitesRequest,
    CorporationDiscordInvitesSent,
)
from eveonline.helpers.corporations.discord_member_invites import (
    InviteError,
    send_invites,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation

PATH = "corporations/{corporation_id}/discord/invites"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: CorporationDiscordInvitesSent,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Invite members to the corporation's Discord by bot DM (CEO and directors)",
}


def post_corporation_discord_invites(
    request, corporation_id: int, payload: CorporationDiscordInvitesRequest
):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    try:
        result = send_invites(
            corporation, request.user, payload.user_ids, payload.note
        )
    except InviteError as error:
        return 400, ErrorResponse(detail=error.code)
    return CorporationDiscordInvitesSent(
        sent=[invite.user_id for invite in result.sent],
        skipped=[
            CorporationDiscordInviteSkip(user_id=user_id, reason=reason)
            for user_id, reason in result.skipped.items()
        ],
        minutes=result.minutes,
    )

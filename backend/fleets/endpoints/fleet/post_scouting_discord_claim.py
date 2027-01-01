"""POST /scouting/{request_id}/discord-claim: Take and Hand back in Discord.

The bot calls it for the Discord user who pressed the button on a fleet's
scouting post, and shows them the answer privately. Every answer a pilot can
act on is a 200 with the words; an error is only for a caller who isn't the
bot.
"""

from types import SimpleNamespace

from app.errors import ErrorResponse
from app.links import account_url, fleet_scouting_url
from authentication import AuthBearer, is_service_account
from discord.models import DiscordUser
from fleets.endpoints.helpers import _fleet_authorized
from fleets.endpoints.schemas import (
    ScoutDiscordClaimReply,
    ScoutDiscordClaimRequest,
)
from fleets.helpers import scouting
from fleets.helpers.scouting_message import scout_mention
from fleets.models import EveFleetScoutRequest
from notifications.discord_format import escape_markdown

PATH = "/scouting/{request_id}/discord-claim"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ScoutDiscordClaimReply, 403: ErrorResponse},
    "description": (
        "Take or Hand back on a fleet's scouting post (bot): does it for the "
        "Discord user who pressed, and returns the private reply to show "
        "them."
    ),
}

NOT_LINKED = (
    "Your Discord isn't linked to an account on our site yet. Sign in there "
    "with Discord, then press Take again."
)


def post_scouting_discord_claim(
    request, request_id: int, payload: ScoutDiscordClaimRequest
):
    discord_user = (
        DiscordUser.objects.select_related("user")
        .filter(id=payload.discord_user_id)
        .first()
    )
    pilot = discord_user.user if discord_user else None
    if request.user != pilot and not is_service_account(request.user):
        return 403, ErrorResponse(detail="Not authorized.")
    if pilot is None:
        return ScoutDiscordClaimReply(
            message=NOT_LINKED, link_label="Sign in", link_url=account_url()
        )
    asked = (
        EveFleetScoutRequest.objects.select_related("eve_fleet")
        .filter(pk=request_id)
        .first()
    )
    # A fleet they can't see is answered like one that is gone.
    if asked is None or not _fleet_authorized(
        SimpleNamespace(user=pilot), asked.eve_fleet
    ):
        return ScoutDiscordClaimReply(message=scouting.GONE)
    name = escape_markdown(asked.title)
    try:
        if payload.take:
            scouting.take(pilot, asked.eve_fleet, request_id)
        else:
            scouting.hand_back(pilot, asked.eve_fleet, request_id)
    except scouting.ScoutError as refused:
        asked = EveFleetScoutRequest.objects.filter(pk=request_id).first()
        holder = asked.taken_by_id if asked else None
        if payload.take and refused.status_code == 409 and holder:
            scout = scout_mention(holder)
            if scout and not scouting.is_over(asked.eve_fleet):
                return ScoutDiscordClaimReply(
                    message=f"{scout} already took {name}."
                )
        return ScoutDiscordClaimReply(message=str(refused))
    if not payload.take:
        return ScoutDiscordClaimReply(message=f"You handed {name} back.")
    return ScoutDiscordClaimReply(
        message=(
            f"{name} is yours. Copy everyone in Local and send it to the FC."
        ),
        link_label="Send Local",
        link_url=fleet_scouting_url(asked.eve_fleet_id),
        held=True,
    )

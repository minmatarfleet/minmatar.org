"""POST /corporations/{corporation_id}/discord/invites/refresh - read who
is on the corporation's Discord again (#3639)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.outbox import on_commit_enqueue
from discord.tasks import refresh_guild_member_list
from eveonline.endpoints.corporations.schemas import (
    CorporationDiscordInvitesRefresh,
)
from eveonline.helpers.corporations.discord_bot import is_connected
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation

PATH = "corporations/{corporation_id}/discord/invites/refresh"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: CorporationDiscordInvitesRefresh,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Read the corporation's Discord member list again (CEO and directors)",
}


def post_corporation_discord_invites_refresh(request, corporation_id: int):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    if not is_connected(corporation) or corporation.discord_guild_id is None:
        return 400, ErrorResponse(detail="not_connected")
    # The task's cooldown keeps this to one read per server every 5 min.
    # Inside the window nothing is queued, and the page says so.
    if refresh_guild_member_list.cooling_down(corporation.discord_guild_id):
        return CorporationDiscordInvitesRefresh(queued=False)
    on_commit_enqueue(
        refresh_guild_member_list,
        args=(corporation.discord_guild_id,),
        context=f"corporation {corporation.corporation_id} member list",
    )
    return CorporationDiscordInvitesRefresh(queued=True)

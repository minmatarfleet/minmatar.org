"""GET "/external-guild/join" — Discord OAuth URL for tribe group external guild."""

from typing import Optional

from django.conf import settings
from ninja import Router, Schema

from app.links import site_url
from authentication import AuthBearer
from discord.client import discord_authorize_url
from tribes.helpers.external_guild import (
    allowlisted_redirect_url,
    binding_for_group,
    encode_oauth_state,
    group_page_path,
    seat_for_user_group,
)
from tribes.models import TribeExternalGuildSeat, TribeGroup


class ExternalGuildJoinSchema(Schema):
    authorize_url: str
    group_id: int
    status: str


class ExternalGuildJoinErrorSchema(Schema):
    """Why a join can't start. The website shows a message per `code`."""

    detail: str
    # misconfigured | no_binding | no_seat | seat_status
    code: str
    # The group's page, where the website shows the message.
    return_path: Optional[str] = None


PATH = "/external-guild/join"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Discord OAuth authorize URL to join a tribe group's external guild.",
    "response": {
        200: ExternalGuildJoinSchema,
        400: ExternalGuildJoinErrorSchema,
        404: ExternalGuildJoinErrorSchema,
    },
    "auth": AuthBearer(),
}

router = Router(tags=["Tribes - External Guild"])


def get_external_guild_join(
    request,
    group_id: int,
    redirect_url: str = "",
):
    group = TribeGroup.objects.filter(pk=group_id).first()
    return_path = group_page_path(group) if group else None

    def refuse(status: int, code: str, detail: str):
        return status, ExternalGuildJoinErrorSchema(
            detail=detail, code=code, return_path=return_path
        )

    redirect_uri = getattr(settings, "DISCORD_EXTERNAL_GUILD_REDIRECT_URL", "")
    if not redirect_uri:
        return refuse(
            400,
            "misconfigured",
            "External guild OAuth is not configured "
            "(DISCORD_EXTERNAL_GUILD_REDIRECT_URL).",
        )

    binding = binding_for_group(group_id)
    if binding is None:
        return refuse(
            404, "no_binding", "No external Discord guild for this group."
        )

    seat = seat_for_user_group(request.user, group_id)
    if seat is None:
        return refuse(
            404, "no_seat", "No pending external guild seat for this user."
        )
    if seat.status not in (
        TribeExternalGuildSeat.STATUS_PENDING_JOIN,
        TribeExternalGuildSeat.STATUS_PRESENT,
    ):
        return refuse(
            400,
            "seat_status",
            f"Seat status '{seat.status}' cannot start a join.",
        )

    state = encode_oauth_state(
        group_id=group_id,
        user_id=request.user.id,
        redirect_url=allowlisted_redirect_url(
            redirect_url or f"{site_url()}{return_path}"
        ),
    )
    return 200, ExternalGuildJoinSchema(
        authorize_url=discord_authorize_url(
            settings.DISCORD_CLIENT_ID, redirect_uri, state=state
        ),
        group_id=group_id,
        status=seat.status,
    )


router.get(PATH, **ROUTE_SPEC)(get_external_guild_join)

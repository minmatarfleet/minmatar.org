"""GET "/discord-channels" - the guild's text or voice channels."""

from typing import List

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.endpoints.publishing.schemas import (
    DiscordChannelKind,
    DiscordChannelSchema,
)
from tribes.helpers import user_can_manage_group
from tribes.helpers.discord_channels import (
    DiscordChannelsUnavailable,
    channels_of_kind,
)
from tribes.helpers.publishing import KIND_EVENT, publishable_groups

PATH = "/discord-channels"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Discord channels for the group channel and event pickers.",
    "description": (
        "Text channels (group managers only), or voice channels (stage "
        "channels included; also event publishers). Cached "
        "for 10 minutes. 503 when Discord can't be reached, so the picker "
        "can say the list didn't load instead of showing it empty."
    ),
    "response": {
        200: List[DiscordChannelSchema],
        403: ErrorResponse,
        503: ErrorResponse,
    },
    "auth": AuthBearer(),
}

router = Router(tags=["Tribes - Publishing"])


def get_discord_channels(
    request, kind: DiscordChannelKind = DiscordChannelKind.TEXT
):
    # Managers can always publish, so this covers both.
    groups = publishable_groups(request.user, KIND_EVENT)
    if not groups:
        return 403, {
            "detail": "Only group managers and event publishers can list "
            "channels."
        }
    # Event publishers pick a voice channel for the event. The text channel
    # list (where a group's posts go) is for people who manage a group.
    if kind == DiscordChannelKind.TEXT and not any(
        user_can_manage_group(request.user, group) for group in groups
    ):
        return 403, {"detail": "Only group managers can list text channels."}
    try:
        channels = channels_of_kind(kind.value, strict=True)
    except DiscordChannelsUnavailable:
        return 503, {
            "detail": "Discord didn't answer, so the channel list didn't "
            "load. Try again later."
        }
    return 200, [
        DiscordChannelSchema(id=str(c["id"]), name=c["name"], type=c["type"])
        for c in channels
    ]


router.get(PATH, **ROUTE_SPEC)(get_discord_channels)

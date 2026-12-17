"""PUT "/setup/discord" - the channels that announce new posts."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import setup
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import DiscordChannelsIn, SetupOut

PATH = "/setup/discord"
METHOD = "put"
ROUTE_SPEC = {
    "response": {200: SetupOut, 400: ErrorResponse, 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "Set the Discord channels for YouTube, Instagram and TikTok posts",
}


def put_setup_discord(request, payload: DiscordChannelsIn):
    denied = denied_approve(request.user)
    if denied:
        return denied
    try:
        setup.set_discord_channels(
            payload.youtube_channel_id.strip(),
            payload.instagram_channel_id.strip(),
            payload.tiktok_channel_id.strip(),
        )
    except ValueError as e:
        return 400, ErrorResponse(detail=str(e))
    return 200, setup.page()

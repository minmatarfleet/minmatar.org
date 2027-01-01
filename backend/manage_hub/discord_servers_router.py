"""/api/manage/discord-servers: what the bot can do on each Discord server it
is in, and the steps that take away what it doesn't need. Superusers only."""

from ninja import Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from discord import server_review
from discord.schemas import DiscordChannelName

router = Router(tags=["Manage"])

SUPERUSERS_ONLY = "Superusers only."


class DiscordServerRow(Schema):
    id: str
    name: str
    # Why the bot can do more there than it needs: administrator, unused,
    # kicks, gives_roles or other; unknown until Discord was read; else "".
    reason: str


class DiscordServerPermissionGroup(Schema):
    # An ability of discord.bot_permissions, or a main_ group.
    key: str
    # Discord's own names, as its role settings list them.
    permissions: list[str]
    # Of those, the ones its role doesn't have. Empty for an administrator.
    off: list[str]


class DiscordServerDetail(DiscordServerRow):
    is_main: bool
    # The corporations, tribes, groups and campaigns that use it.
    used_by: list[str]
    # Discord answered just now; else this is what was last stored.
    answered: bool
    # Channels the site posts in that the bot couldn't reach without
    # Administrator.
    lost_channels: list[DiscordChannelName]
    groups: list[DiscordServerPermissionGroup]
    # Permissions its role has that nothing here needs.
    extra: list[str]


@router.get(
    "/discord-servers",
    response={200: list[DiscordServerRow], 403: ErrorResponse},
    auth=AuthBearer(),
    summary="Discord servers, and where the bot can do more than it needs",
)
def get_discord_servers(request):
    if not request.user.is_superuser:
        return 403, ErrorResponse(detail=SUPERUSERS_ONLY)
    return 200, server_review.servers()


@router.get(
    "/discord-servers/{guild_id}",
    response={
        200: DiscordServerDetail,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="What the bot needs on one server, read from Discord now",
)
def get_discord_server(request, guild_id: str):
    if not request.user.is_superuser:
        return 403, ErrorResponse(detail=SUPERUSERS_ONLY)
    found = server_review.server(int(guild_id)) if guild_id.isdigit() else None
    if found is None:
        return 404, ErrorResponse(detail="The bot isn't in that server.")
    return 200, found

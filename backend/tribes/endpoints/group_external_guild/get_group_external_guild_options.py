"""GET "/groups/{group_id}/external-guild/options?guild_id=" - a server's roles and text channels (#3001)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.client import DiscordError
from tribes.endpoints.group_external_guild.common import load_group
from tribes.endpoints.group_external_guild.schemas import GuildOptionsResponse
from tribes.helpers.external_guild_edit import (
    available_guilds,
    guild_roles,
    guild_text_channels,
)

PATH = "/groups/{group_id}/external-guild/options"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "A server's roles and text channels, to bind the group (People Team)",
    "response": {
        200: GuildOptionsResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        502: ErrorResponse,
    },
    "auth": AuthBearer(),
}


def get_group_external_guild_options(request, group_id: int, guild_id: str):
    group, refused = load_group(request, group_id, edit=True)
    if refused:
        return refused
    guild = (
        available_guilds(group).filter(guild_id=int(guild_id)).first()
        if guild_id.isdigit()
        else None
    )
    if guild is None:
        return 404, {"detail": "Server not found."}
    try:
        roles = guild_roles(guild)
    except DiscordError:
        return 502, {"detail": f"Couldn't read the roles of {guild.name}."}
    return {
        "roles": [{"id": str(r["id"]), "name": r["name"]} for r in roles],
        "channels": [
            {"id": str(c.channel_id), "name": c.name}
            for c in guild_text_channels(guild)
        ],
    }

"""Discord role mapping on a tribe's own server."""

from datetime import datetime

from pydantic import BaseModel, Field

from discord.schemas import DiscordBotAccess


class TribeDiscordRole(BaseModel):
    id: str
    name: str


class TribeDiscordMapping(BaseModel):
    state: str
    role_id: str | None = None
    problem: str | None = None


class TribeDiscordSettings(BaseModel):
    available: bool = False
    connected: bool = False
    guild_name: str | None = None
    # What the bot can do on the server, or what to pick before adding it.
    bot_access: DiscordBotAccess
    can_manage_roles: bool = False
    checked: bool = False
    checked_at: datetime | None = None
    roles: list[TribeDiscordRole] = Field(default_factory=list)
    mappings: list[TribeDiscordMapping] = Field(default_factory=list)


class TribeDiscordMappingUpdate(BaseModel):
    mappings: list[TribeDiscordMapping] = Field(default_factory=list)

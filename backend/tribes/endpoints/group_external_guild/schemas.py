"""Request and response bodies of a group's external Discord server settings (#3001)."""

from typing import List, Optional

from pydantic import BaseModel

from discord.schemas import DiscordBotAccess


class NamedDiscordId(BaseModel):
    # Snowflakes as strings: JavaScript numbers can't hold them.
    id: str
    name: str


class ExternalGuildBindingOut(BaseModel):
    guild_id: str
    guild_name: str
    member_role_id: str
    member_role_name: Optional[str] = None
    alert_channel_id: Optional[str] = None
    alert_channel_name: Optional[str] = None
    is_active: bool
    # Seats joining, present, being removed or failing removal.
    live_seats: int
    # Members the bot couldn't remove (cleanup_failed).
    stuck_seats: int = 0


class GroupExternalGuildResponse(BaseModel):
    binding: Optional[ExternalGuildBindingOut] = None
    # Servers this group could bind to (People Team only; empty for chiefs).
    guilds: List[NamedDiscordId]
    # What the bot can do on the bound server, or what to pick before adding
    # it to one.
    bot_access: DiscordBotAccess
    # False when the site isn't set up for bot installs.
    bot_available: bool = False
    # The viewer may change the binding (People Team).
    can_edit: bool


class GuildOptionsResponse(BaseModel):
    roles: List[NamedDiscordId]
    channels: List[NamedDiscordId]


class ExternalGuildBindingIn(BaseModel):
    guild_id: str
    member_role_id: str
    alert_channel_id: Optional[str] = None
    is_active: bool = True

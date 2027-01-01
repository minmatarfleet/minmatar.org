"""Admin › Discord servers: where the bot can do more than the site needs, and
the steps that take it back.

A server added through the site can be reduced from its own page. Our main
server wasn't added that way, and adding the bot to it again would reset its
role, so these steps are done by hand in Discord and checked from here.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from discord import bot_permissions as bot
from discord.models import DiscordGuild

# Discord's own names, as its role settings list them.
PERMISSION_NAMES = {
    bot.VIEW_CHANNEL: "View Channels",
    bot.CREATE_INSTANT_INVITE: "Create Invite",
    bot.KICK_MEMBERS: "Kick Members",
    1 << 4: "Manage Channels",
    1 << 6: "Add Reactions",
    bot.SEND_MESSAGES: "Send Messages",
    bot.EMBED_LINKS: "Embed Links",
    1 << 15: "Attach Files",
    bot.READ_MESSAGE_HISTORY: "Read Message History",
    bot.MENTION_EVERYONE: "Mention @everyone, @here and All Roles",
    bot.MANAGE_NICKNAMES: "Manage Nicknames",
    bot.MANAGE_ROLES: "Manage Roles",
    1 << 34: "Manage Threads",
    1 << 35: "Create Public Threads",
    1 << 36: "Create Private Threads",
    1 << 38: "Send Messages in Threads",
    1 << 44: "Create Events",
    1 << 51: "Pin Messages",
}
_BITS = {name: bit for bit, name in PERMISSION_NAMES.items()}

# What the site, its tasks and our assistants do on the main server.
MAIN_GROUPS = {
    "main_post": (
        "View Channels",
        "Send Messages",
        "Send Messages in Threads",
        "Embed Links",
        "Attach Files",
        "Add Reactions",
        "Read Message History",
        "Mention @everyone, @here and All Roles",
    ),
    "main_threads": (
        "Create Public Threads",
        "Create Private Threads",
        "Manage Threads",
        "Pin Messages",
    ),
    "main_roles": ("Manage Roles", "Manage Nicknames"),
    "main_invite": ("Create Invite",),
    "main_events": ("Create Events",),
    "main_channels": ("Manage Channels",),
}

ADMINISTRATOR = "administrator"
UNUSED = "unused"
KICKS = "kicks"
GIVES_ROLES = "gives_roles"
OTHER = "other"
UNKNOWN = "unknown"


@dataclass(frozen=True)
class Needs:
    """What a server's uses need, by what it is for."""

    used_by: tuple[str, ...]
    groups: dict[str, tuple[str, ...]]
    # Abilities its uses are set up for; None on the main server.
    in_use: frozenset | None

    @property
    def bits(self) -> int:
        found = 0
        for names in self.groups.values():
            for name in names:
                found |= _BITS[name]
        return found


def _names(bits: int) -> tuple[str, ...]:
    return tuple(
        name for bit, name in PERMISSION_NAMES.items() if bits & bit == bit
    )


def _needs(guild: DiscordGuild, uses: list[bot.Use]) -> Needs:
    if guild.is_primary or guild.guild_id == int(
        settings.DISCORD_GUILD_ID or 0
    ):
        return Needs((), MAIN_GROUPS, None)
    on, in_use = set(), set()
    for use in uses:
        on |= bot.starts_on(use.kind, guild, use.in_use)
        in_use |= use.in_use
    if guild.bot_permissions is not None and not guild.bot_is_administrator:
        # Held, but nothing there uses it: something to turn off.
        on -= {bot.KICK, bot.ROLES} - in_use
    return Needs(
        tuple(dict.fromkeys(use.name for use in uses)),
        {
            key: _names(bits)
            for key, bits in bot.ABILITIES.items()
            if key in on
        },
        frozenset(in_use),
    )


def _more_than_needed(guild: DiscordGuild, needs: Needs) -> str:
    """Why the bot can do more here than it needs; blank when it can't."""
    bits = guild.bot_permissions
    if guild.bot_is_administrator:
        return ADMINISTRATOR
    if bits is None:
        return UNKNOWN
    if needs.in_use is not None:
        if not needs.used_by:
            return UNUSED
        # These two change people, so holding them without a use matters.
        if bot.KICK not in needs.in_use and bot.holds(bits, bot.KICK):
            return KICKS
        if bot.ROLES not in needs.in_use and bot.holds(bits, bot.ROLES):
            return GIVES_ROLES
    return OTHER if bits & ~needs.bits else ""


def _row(guild: DiscordGuild, needs: Needs) -> dict:
    return {
        "id": str(guild.guild_id),
        "name": guild.name,
        "reason": _more_than_needed(guild, needs),
    }


def servers() -> list[dict]:
    """Every server the bot is in, from what was last stored (the
    6-hourly guild sync, and each install)."""
    guilds = list(
        DiscordGuild.objects.filter(is_active=True).order_by(
            "-is_primary", "name"
        )
    )
    uses = bot.uses_by_server(guilds)
    return [_row(guild, _needs(guild, uses[guild.pk])) for guild in guilds]


def server(guild_id: int) -> dict | None:
    """One server read from Discord now: the channels to add the bot to, and
    what its role needs with what is still off."""
    guild = DiscordGuild.objects.filter(
        guild_id=guild_id, is_active=True
    ).first()
    if guild is None:
        return None
    read = bot.refresh(guild, force=True)
    needs = _needs(guild, bot.guild_uses(guild))
    held = guild.bot_permissions or 0
    administrator = bool(guild.bot_is_administrator)
    lost = (
        bot.lost_channels(guild, read, needs.bits if administrator else held)
        if read is not None
        else None
    )
    return {
        **_row(guild, needs),
        "is_main": needs.in_use is None,
        "used_by": list(needs.used_by),
        "answered": lost is not None,
        "lost_channels": lost or [],
        "groups": [
            {
                "key": key,
                "permissions": list(names),
                # Administrator hides what the role itself has on.
                "off": (
                    []
                    if administrator or guild.bot_permissions is None
                    else [name for name in names if not held & _BITS[name]]
                ),
            }
            for key, names in needs.groups.items()
        ],
        "extra": ([] if administrator else list(_names(held & ~needs.bits))),
    }

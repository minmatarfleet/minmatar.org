"""Bind a tribe group to a secondary Discord server from the site (#3001).

A binding (``TribeExternalGuild``) lets the group's active members join
another Discord server the bot is in, gives them a member role there, and
removes the seats of members who leave (``tribes.helpers.external_guild``).
It can hand out a role on another server, so changing it is for structure
managers (the People Team); chiefs see it. Seats are sync state and stay
admin-only. A binding is switched off rather than deleted.
"""

from __future__ import annotations

from django.db import transaction

from discord.client import DiscordClient
from discord.models import DiscordChannel, DiscordGuild
from tribes.models import (
    TribeExternalGuild,
    TribeExternalGuildSeat,
    TribeGroup,
)

LIVE_SEATS = (
    TribeExternalGuildSeat.STATUS_PENDING_JOIN,
    TribeExternalGuildSeat.STATUS_PRESENT,
    TribeExternalGuildSeat.STATUS_PENDING_REMOVE,
    TribeExternalGuildSeat.STATUS_CLEANUP_FAILED,
)


class ExternalGuildError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def available_guilds(group: TribeGroup):
    """Servers the bot is in that this group could bind to: not the
    alliance's own, not bound to another group."""
    taken = TribeExternalGuild.objects.exclude(tribe_group=group).values(
        "guild_id"
    )
    return (
        DiscordGuild.objects.filter(is_active=True, is_primary=False)
        .exclude(pk__in=taken)
        .order_by("name")
    )


def guild_roles(guild: DiscordGuild) -> list[dict]:
    """The server's roles (live from Discord), without @everyone and
    roles another integration manages."""
    roles = DiscordClient.for_guild(guild.guild_id).get_roles() or []
    return sorted(
        (
            {"id": int(role["id"]), "name": str(role.get("name", ""))}
            for role in roles
            if str(role.get("id")) != str(guild.guild_id)
            and not role.get("managed")
        ),
        key=lambda role: role["name"].casefold(),
    )


def guild_text_channels(guild: DiscordGuild):
    return guild.channels.filter(channel_type=DiscordChannel.TEXT).order_by(
        "name"
    )


def live_seats(binding: TribeExternalGuild | None) -> int:
    if binding is None:
        return 0
    return binding.seats.filter(status__in=LIVE_SEATS).count()


def save_binding(
    group: TribeGroup,
    *,
    guild_id: int,
    member_role_id: int,
    alert_channel_id: int | None,
    is_active: bool,
) -> TribeExternalGuild:
    guild = available_guilds(group).filter(guild_id=guild_id).first()
    if guild is None:
        raise ExternalGuildError(
            "Pick a server the bot is in that no other group uses."
        )
    if member_role_id not in {r["id"] for r in guild_roles(guild)}:
        raise ExternalGuildError(f"Pick a role on {guild.name}.")
    if (
        alert_channel_id
        and not guild_text_channels(guild)
        .filter(channel_id=alert_channel_id)
        .exists()
    ):
        raise ExternalGuildError(f"Pick a text channel on {guild.name}.")
    with transaction.atomic():
        binding = (
            TribeExternalGuild.objects.select_for_update()
            .filter(tribe_group=group)
            .first()
        )
        if binding is None:
            return TribeExternalGuild.objects.create(
                tribe_group=group,
                guild=guild,
                member_role_id=member_role_id,
                alert_channel_id=alert_channel_id or None,
                is_active=is_active,
            )
        if binding.guild_id != guild.pk and live_seats(binding):
            raise ExternalGuildError(
                "Members still have seats on the current server: switch the "
                "binding off and wait for them to clear before moving it."
            )
        binding.guild = guild
        binding.member_role_id = member_role_id
        binding.alert_channel_id = alert_channel_id or None
        binding.is_active = is_active
        binding.save()
    return binding

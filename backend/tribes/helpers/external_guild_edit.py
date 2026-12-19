"""Bind a tribe group to a secondary Discord server from the site (#3001).

A binding (``TribeExternalGuild``) lets the group's active members join
another Discord server the bot is in, gives them a member role there, and
takes it away from members who leave (``tribes.helpers.external_guild``).
It can hand out a role on another server, so changing it is for structure
managers (the People Team), who needn't lead the group; chiefs see it. Seats
are sync state and stay admin-only.

Switching a binding off pauses it: nothing is synced and nobody is touched.
Moving it to another server leaves everyone on the old one as they are and
starts again; changing the member role gives seated members the new role and
leaves the old one on them. Every save writes an audit entry.
"""

from __future__ import annotations

from django.db import transaction

from discord.client import RequestDiscordClient
from discord.guild_roles import assignable_roles
from discord.models import DiscordGuild
from tribes.helpers.config_log import log_change
from tribes.helpers.external_guild import LIVE_SEATS
from tribes.helpers.structure import StructureError
from tribes.models import (
    TribeExternalGuild,
    TribeExternalGuildSeat,
    TribeGroup,
)


def available_guilds(group: TribeGroup):
    """Servers the bot is in that this group could bind to: not the
    alliance's own, not bound to another group, and not a corporation's or
    tribe's own server (binding one would stop its role sync and refuse its
    bot reinstall, ``discord.guild_roles._protected``)."""
    taken = TribeExternalGuild.objects.exclude(tribe_group=group).values(
        "guild_id"
    )
    return (
        DiscordGuild.objects.filter(is_active=True, is_primary=False)
        .exclude(pk__in=taken)
        .exclude(corporations__isnull=False)
        .exclude(tribes__isnull=False)
        .distinct()
        .order_by("name")
    )


def guild_roles(guild: DiscordGuild) -> list[dict]:
    """Roles the bot may give every group member on the server, live from
    Discord (``discord.guild_roles.assignable_roles``), by name."""
    try:
        roles = assignable_roles(
            guild, RequestDiscordClient.for_guild(guild.guild_id)
        )
    except Exception as exc:  # pylint: disable=broad-except
        raise StructureError(
            f"Couldn't read the roles of {guild.name}.", status_code=502
        ) from exc
    return sorted(roles, key=lambda role: role["name"].casefold())


def guild_text_channels(guild: DiscordGuild) -> list[dict]:
    """The server's text channels, live: nothing stores another server's."""
    try:
        channels = RequestDiscordClient.for_guild(
            guild.guild_id
        ).get_guild_channels()
    except Exception as exc:  # pylint: disable=broad-except
        raise StructureError(
            f"Couldn't read the channels of {guild.name}.", status_code=502
        ) from exc
    return sorted(
        (
            {"id": c["id"], "name": c["name"]}
            for c in channels
            if c["type"] == "text"
        ),
        key=lambda channel: channel["name"].casefold(),
    )


def live_seats(binding: TribeExternalGuild | None) -> int:
    if binding is None:
        return 0
    return binding.seats.filter(status__in=LIVE_SEATS).count()


def _channel_name(guild, channel_id: int, current) -> str:
    """The alerts channel's name, kept when the choice didn't change."""
    if current is not None and current.alert_channel_id == channel_id:
        return current.alert_channel_name
    for channel in guild_text_channels(guild):
        if channel["id"] == channel_id:
            return channel["name"]
    raise StructureError(f"Pick a text channel on {guild.name}.")


def _role_name(guild, role_id: int, current, *, is_active: bool) -> str:
    """The member role's name. An unchanged role can be switched off without
    asking Discord, so a binding the bot has left can still be paused."""
    if current is not None and current.member_role_id == role_id:
        if not is_active:
            return current.member_role_name
    for role in guild_roles(guild):
        if role["id"] == role_id:
            return role["name"]
    raise StructureError(
        f"Pick a role on {guild.name} the bot can give and that grants "
        "no moderation rights."
    )


def save_binding(
    by,
    group: TribeGroup,
    *,
    guild_id: int,
    member_role_id: int,
    alert_channel_id: int | None,
    is_active: bool,
) -> TribeExternalGuild:
    current = (
        TribeExternalGuild.objects.filter(tribe_group=group)
        .select_related("guild")
        .first()
    )
    same_server = current is not None and current.guild.guild_id == guild_id
    # The bound server stays pickable even if the bot left it, so it can
    # still be switched off.
    guild = (
        current.guild
        if same_server
        else available_guilds(group).filter(guild_id=guild_id).first()
    )
    if guild is None:
        raise StructureError(
            "Pick a server the bot is in that no other group, corporation or "
            "tribe uses."
        )
    kept = current if same_server else None
    values = {
        "guild": guild,
        "member_role_id": member_role_id,
        "member_role_name": _role_name(
            guild, member_role_id, kept, is_active=is_active
        ),
        "alert_channel_id": alert_channel_id or None,
        "alert_channel_name": (
            _channel_name(guild, alert_channel_id, kept)
            if alert_channel_id
            else ""
        ),
        "is_active": is_active,
    }
    with transaction.atomic():
        binding = (
            TribeExternalGuild.objects.select_for_update()
            .filter(tribe_group=group)
            .first()
        )
        if binding is None:
            binding = TribeExternalGuild.objects.create(
                tribe_group=group, **values
            )
        else:
            if binding.guild_id != guild.pk:
                # Everyone stays on the old server as they are.
                binding.seats.exclude(
                    status=TribeExternalGuildSeat.STATUS_REMOVED
                ).update(
                    status=TribeExternalGuildSeat.STATUS_REMOVED,
                    invited=False,
                    last_error="",
                    failure_count=0,
                )
            for field, value in values.items():
                setattr(binding, field, value)
            binding.save()
        state = "on" if is_active else "off"
        role_label = values["member_role_name"] or member_role_id
        log_change(
            by,
            "external_guild",
            f"Set the Discord server of {group.tribe.name} / {group.name}: "
            f"{guild.name}, role {role_label}, "
            f"{state}",
            group=group,
            after={
                "guild": guild.name,
                "member_role": str(role_label),
                "is_active": is_active,
            },
        )
    return binding

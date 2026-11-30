"""Bind a tribe group to a secondary Discord server from the site (#3001).

A binding (``TribeExternalGuild``) lets the group's active members join
another Discord server the bot is in, gives them a member role there, and
removes the seats of members who leave (``tribes.helpers.external_guild``).
It can hand out a role on another server, so changing it is for structure
managers (the People Team), who needn't lead the group; chiefs see it. Seats
are sync state and stay admin-only. A binding is switched off rather than
deleted; an off binding drains (``reconcile_external_guilds`` removes its
seats), and it can move to another server or role once no seat is left.
"""

from __future__ import annotations

from django.db import transaction

from discord.client import DiscordClient
from discord.guild_roles import assignable_roles
from discord.models import DiscordChannel, DiscordGuild
from tribes.helpers.external_guild import LIVE_SEATS
from tribes.helpers.structure import StructureError
from tribes.models import (
    TribeExternalGuild,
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
            guild, DiscordClient.for_guild(guild.guild_id)
        )
    except Exception as exc:  # pylint: disable=broad-except
        raise StructureError(
            f"Couldn't read the roles of {guild.name}.", status_code=502
        ) from exc
    return sorted(roles, key=lambda role: role["name"].casefold())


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
    keeps_role = same_server and current.member_role_id == member_role_id
    if not (keeps_role and not is_active) and member_role_id not in {
        r["id"] for r in guild_roles(guild)
    }:
        raise StructureError(
            f"Pick a role on {guild.name} the bot can give and that grants "
            "no moderation rights."
        )
    if (
        alert_channel_id
        and not guild_text_channels(guild)
        .filter(channel_id=alert_channel_id)
        .exists()
    ):
        raise StructureError(f"Pick a text channel on {guild.name}.")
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
        moving = binding.guild_id != guild.pk
        new_role = binding.member_role_id != member_role_id
        if (moving or new_role) and live_seats(binding):
            # apply_seat only adds the member role: changing it under seated
            # members would leave the old role on all of them.
            raise StructureError(
                "Members still have seats with the current role: switch the "
                "binding off and wait for them to clear before changing the "
                "server or the role."
            )
        binding.guild = guild
        binding.member_role_id = member_role_id
        binding.alert_channel_id = alert_channel_id or None
        binding.is_active = is_active
        binding.save()
    return binding

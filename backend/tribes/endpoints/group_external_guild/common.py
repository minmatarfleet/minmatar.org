"""Shared by a group's external Discord server endpoints (#3001)."""

from discord import bot_permissions
from discord.guild_roles import tribe_bot_configured
from tribes.helpers.external_guild_edit import available_guilds, live_seats
from tribes.helpers.permissions import load_managed_group
from tribes.helpers.structure import can_manage_structure
from tribes.models import (
    TribeExternalGuild,
    TribeExternalGuildSeat,
    TribeGroup,
)


def load_group(request, group_id: int, *, edit: bool = False):
    """(group, None), or (None, (status, body)) for unknown or refused.
    Chiefs may look; changing it is for the People Team, who needn't lead
    the group."""
    group, refused = load_managed_group(
        request.user,
        group_id,
        "Only the group's chiefs can see this.",
        allow_structure=True,
    )
    if refused:
        return None, refused
    if edit and not can_manage_structure(request.user):
        return None, (
            403,
            {"detail": "Only the People Team can bind a group to a server."},
        )
    return group, None


def payload(request, group: TribeGroup) -> dict:
    can_edit = can_manage_structure(request.user)
    binding = (
        TribeExternalGuild.objects.filter(tribe_group=group)
        .select_related("guild")
        .first()
    )
    return {
        "binding": (
            {
                "guild_id": str(binding.guild.guild_id),
                "guild_name": binding.guild.name,
                "member_role_id": str(binding.member_role_id),
                "member_role_name": binding.member_role_name or None,
                "alert_channel_id": (
                    str(binding.alert_channel_id)
                    if binding.alert_channel_id
                    else None
                ),
                "alert_channel_name": binding.alert_channel_name or None,
                "is_active": binding.is_active,
                "live_seats": live_seats(binding),
                # Members the bot couldn't remove: the chiefs' task too.
                "stuck_seats": binding.seats.filter(
                    status=TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
                ).count(),
            }
            if binding
            else None
        ),
        "guilds": (
            [
                {"id": str(g.guild_id), "name": g.name}
                for g in available_guilds(group)
            ]
            if can_edit
            else []
        ),
        "bot_access": bot_permissions.access_out(
            bot_permissions.TRIBE_GROUP,
            group.pk,
            binding.guild if binding else None,
        ),
        "bot_available": tribe_bot_configured(),
        "can_edit": can_edit,
    }

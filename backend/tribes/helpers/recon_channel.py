"""Recon's Discord role and private #recon channel, made once by a migration.

It works on the migration's historical models, which fire no auth-group
signals, so the role is made here. Members get it from the hourly
``ensure_tribe_discord_roles``.
"""

import logging

from django.db import transaction

from discord.client import BASE_URL

logger = logging.getLogger(__name__)

CODE = "intel.scouts"
NAME = "Recon"
CHANNEL = "recon"
GUILD_ID = 1041384161505722368  # Minmatar Fleet
TRIBES_CATEGORY_ID = 1479310964292845668

VIEW = 1 << 10
SEND = 1 << 11
HISTORY = 1 << 16


def make_recon_channel(apps, client) -> bool:
    """Make and link what is missing. False when there is nothing to do or
    Discord isn't as expected; running it again is safe."""
    tribe_groups = apps.get_model("tribes", "TribeGroup").objects
    recon = tribe_groups.filter(code=CODE, is_active=True).first()
    if recon is None or recon.discord_channel_id:
        return False
    # Development bots use another server.
    if str(client.guild_id) != str(GUILD_ID):
        return False
    channels = client.get_guild_channels_raw(client.guild_id)
    if not any(c["id"] == str(TRIBES_CATEGORY_ID) for c in channels):
        logger.error("Recon channel: no Tribes category on Discord")
        return False
    if any(c["name"] == CHANNEL for c in channels):
        # Made by hand: who can read it is theirs to decide, so not linked.
        logger.error("Recon channel: #%s already exists", CHANNEL)
        return False
    role_id = _role_id(apps, client, recon)
    if role_id is None:
        return False
    channel = client.post(
        f"{BASE_URL}/guilds/{client.guild_id}/channels",
        json={
            "name": CHANNEL,
            "type": 0,
            "parent_id": str(TRIBES_CATEGORY_ID),
            "permission_overwrites": [
                # @everyone's role id is the server's id.
                _overwrite(client.guild_id, deny=VIEW),
                _overwrite(role_id, allow=VIEW | SEND | HISTORY),
            ],
        },
    ).json()
    recon.discord_channel_id = int(channel["id"])
    recon.save(update_fields=["discord_channel_id"])
    logger.info("Made #%s (%s) for Recon", CHANNEL, channel["id"])
    return True


def _overwrite(role_id, allow: int = 0, deny: int = 0) -> dict:
    return {
        "id": str(role_id),
        "type": 0,
        "allow": str(allow),
        "deny": str(deny),
    }


def _role_id(apps, client, recon) -> int | None:
    """Recon's Discord role, made and linked if it has none. A role or group
    already called Recon is never taken over."""
    auth_groups = apps.get_model("auth", "Group").objects
    discord_roles = apps.get_model("discord", "DiscordRole").objects
    if recon.group_id:
        role = discord_roles.filter(group_id=recon.group_id).first()
        if role is None:
            logger.error("Recon channel: its auth group has no Discord role")
        return role.role_id if role else None
    if auth_groups.filter(name__iexact=NAME).exists() or any(
        role["name"].casefold() == NAME.casefold()
        for role in client.get_roles()
    ):
        logger.error("Recon channel: the name %s is taken", NAME)
        return None
    with transaction.atomic():
        group = auth_groups.create(name=NAME)
        recon.group_id = group.pk
        recon.save(update_fields=["group"])
        # Last: Discord can't be rolled back.
        role_id = int(client.create_role(NAME).json()["id"])
        discord_roles.create(role_id=role_id, name=NAME, group=group)
    return role_id

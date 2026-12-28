"""Shared helpers for Discord-related Django tests."""

from contextlib import contextmanager

from django.contrib.auth.models import Group, User
from django.db.models import signals

from discord.forwarding.matching import Owner
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordRole,
)
from discord.signals import (
    group_post_save,
    resolve_existing_discord_role_from_server,
    user_group_changed,
)


@contextmanager
def without_discord_group_sync():
    """Create auth groups in a test without calling the live Discord API."""
    signals.post_save.disconnect(
        group_post_save,
        sender=Group,
        dispatch_uid="group_post_save",
    )
    signals.m2m_changed.disconnect(
        user_group_changed,
        sender=User.groups.through,
        dispatch_uid="user_group_changed",
    )
    try:
        yield
    finally:
        reconnect_discord_group_signals()


def reconnect_discord_group_signals() -> None:
    """
    Re-attach Discord group sync signals after tests that disconnect them.

    Idempotent via dispatch_uid. Use in setUp/tearDown so fail-closed cases
    still exercise m2m sync after other suites mute the signals.
    """
    signals.post_save.connect(
        group_post_save,
        sender=Group,
        dispatch_uid="group_post_save",
    )
    signals.pre_save.connect(
        resolve_existing_discord_role_from_server,
        sender=DiscordRole,
        dispatch_uid="resolve_existing_discord_role_from_server",
    )
    signals.m2m_changed.connect(
        user_group_changed,
        sender=User.groups.through,
        dispatch_uid="user_group_changed",
    )


def alliance_rule(channel: DiscordChannel, event) -> DiscordChannel:
    """Send one of the alliance's own events to the channel."""
    DiscordChannelForwardingRule.register(
        channel=channel, event=event, owner=Owner.ALLIANCE
    )
    return channel

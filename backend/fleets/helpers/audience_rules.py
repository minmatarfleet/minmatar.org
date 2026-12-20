"""Keep each audience's start ping rule matching the channel picked on it
(``discord.forwarding.mirror``)."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Exists, OuterRef, Q

from discord.forwarding.matching import Event, Owner
from discord.forwarding.mirror import mirror_channel
from discord.models import DiscordChannelForwardingRule
from fleets.models import EveFleetAudience


def sync_all() -> None:
    """Catch edits that skipped the save signal, as for campaigns."""
    ruled = DiscordChannelForwardingRule.objects.filter(
        audience=OuterRef("pk")
    )
    for audience in EveFleetAudience.objects.filter(
        Q(discord_channel_id__isnull=False) | Exists(ruled)
    ):
        sync_audience(audience)


def sync_audience(audience) -> None:
    mirror_channel(
        audience.discord_channel_id,
        (Event.FLEET_PING,),
        guild_id=settings.DISCORD_GUILD_ID,
        owner=Owner.ALLIANCE,
        audience=audience,
        # Not a rule that also names a campaign: that one was made in admin.
        campaign=None,
        tribe_group=None,
    )

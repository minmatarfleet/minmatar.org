"""The bot asks a finished fleet to share the fight, in the channel its
start ping went to. See docs/fleets/share-the-fight.md."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from discord.outbox import on_commit_enqueue, queue_channel_message
from fleets.helpers.aar import engagements
from fleets.helpers.fights import timeline
from fleets.models import EveFleet, EveFleetInstance
from fleets.notifications import get_share_fight_notification

# Killmails take a few minutes to reach us after the last fight. When none
# are here by then the feed may be behind, so it looks once more after the
# zKillboard sweep (fights.timeline.SWEEP_AFTER) has filled the gaps.
WAIT = timedelta(minutes=10)
LAST_LOOK = timedelta(minutes=35)


def queue_ask(fleet: EveFleet, *, last_look: bool = False) -> None:
    # pylint: disable=import-outside-toplevel
    from fleets.tasks import ask_fleet_for_media

    on_commit_enqueue(
        ask_fleet_for_media,
        (fleet.id, last_look),
        context=f"fleet {fleet.id} share the fight",
        countdown=int(
            (LAST_LOOK - WAIT if last_look else WAIT).total_seconds()
        ),
    )


def ask(fleet_id: int, last_look: bool = False) -> str:
    """Post the message once. Returns why not, or "asked"."""
    fleet = EveFleet.objects.filter(pk=fleet_id).first()
    if fleet is None or fleet.status == "cancelled":
        return "no fleet"
    if fleet.invite_only:
        # Its thread is closed by now, and its media is nobody else's to see.
        return "private"
    instances = EveFleetInstance.objects.filter(eve_fleet=fleet)
    if not instances.exists() or timeline.is_live(fleet):
        return "not over"
    ping = fleet.start_ping()
    if ping is None or not ping.channel_id:
        return "no channel"
    timeline.rebuild(fleet)
    if not engagements(fleet):
        if last_look:
            return "no fight"
        queue_ask(fleet, last_look=True)
        return "no fight yet"
    claimed = EveFleet.objects.filter(
        pk=fleet.pk, share_asked_at__isnull=True
    ).update(share_asked_at=timezone.now())
    if not claimed:
        return "already asked"
    fc = fleet.fleet_commander
    queue_channel_message(
        ping.channel_id,
        payload=get_share_fight_notification(
            fleet.id,
            " ".join(fleet.objective.split()) or f"Fleet {fleet.id}",
            fc.character_name if fc else "",
            fc.character_id if fc else 0,
        ),
        context=f"fleet {fleet.id} share the fight",
    )
    return "asked"

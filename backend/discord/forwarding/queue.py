"""Ask for a refresh of every channel that has, or had, a board."""

from __future__ import annotations

from discord.forwarding.matching import Event
from discord.models import DiscordBoard, DiscordChannelForwardingRule
from discord.outbox import on_commit_enqueue

SCHEDULE = Event.FLEET_SCHEDULE.value
TIMERBOARD = Event.TIMERBOARD.value
# Saves within a couple of seconds share one refresh per channel.
REFRESH_DELAY_SECONDS = 2


def board_channel_ids(event: str) -> list[int]:
    registered = DiscordChannelForwardingRule.objects.filter(
        event=event
    ).values_list("channel__channel_id", flat=True)
    # A channel nothing is registered on any more still has a message.
    posted = DiscordBoard.objects.filter(event=event).values_list(
        "channel_id", flat=True
    )
    return sorted(set(registered) | set(posted))


def queue_boards(event: str) -> None:
    """Refresh every board of one event from a worker, after commit. What
    changed may join or leave any of them, and there are few."""
    # pylint: disable-next=import-outside-toplevel
    from discord.tasks import refresh_board

    for channel_id in board_channel_ids(event):
        on_commit_enqueue(
            refresh_board,
            (channel_id, event),
            context=f"{event} board in channel {channel_id}",
            countdown=REFRESH_DELAY_SECONDS,
        )


def queue_schedule_boards() -> None:
    queue_boards(SCHEDULE)

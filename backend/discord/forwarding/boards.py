"""Keep the one message a channel has for an event up to date.

The "Stored Discord message" pattern (docs/architecture/patterns.md): one
sender claims the board under a row lock and calls Discord outside it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from requests import HTTPError

from discord.channel_exposure import PAUSED_REASON
from discord.delivery import delivery_error
from discord.forwarding import registry
from discord.forwarding.matching import Event
from discord.models import DiscordBoard, DiscordChannelForwardingRule

logger = logging.getLogger(__name__)

SEND_CLAIM = timedelta(minutes=5)
BUSY = "busy"
UPDATED_FOOTER = re.compile(r"\n?-# Updated <t:\d+:R>")
# The first post on a channel removes the bot's earlier messages that start
# with this, and nothing else: a channel may hold pings too.
ADOPT_HEADERS = {
    Event.FLEET_SCHEDULE: re.compile(r"## Fleet Schedule"),
    Event.TIMERBOARD: re.compile(r"## .+ · Timers$", re.MULTILINE),
}


def is_old_board(event: str, content: str) -> bool:
    header = ADOPT_HEADERS.get(event)
    return bool(header and header.match(content))


def refresh_board(channel_id: int, event: str, client):
    """Post, edit or remove the channel's message. Returns ``BUSY`` when
    another sender has it: try again shortly."""
    rows = list(
        DiscordChannelForwardingRule.objects.filter(
            channel__channel_id=channel_id, event=event
        )
        .select_related(
            "channel__guild",
            "corporation__alliance",
            "corporation__faction",
            "campaign",
            "campaign_link__campaign",
            "campaign_link__linked_by",
        )
        .prefetch_related("corporation__group_follows")
    )
    standing = registry.STANDINGS.get(event, lambda row: registry.LIVE)
    standings = [(row, standing(row)) for row in rows]
    live = [
        row
        for row, state in standings
        if state == registry.LIVE and row.paused_at is None
    ]
    # With nothing left to rebuild from, a revoked rule's content
    # must not stay up beside a paused or frozen one.
    revoked = any(state == registry.REVOKED for _, state in standings)
    # Nor may a message outsiders can read, while that is why it is paused.
    exposed = any(row.paused_reason == PAUSED_REASON for row in rows)
    if not standings or ((revoked or exposed) and not live):
        return _remove(channel_id, event, client)
    rows = live
    builder = registry.BUILDERS.get(event)
    if not rows or builder is None:
        return None
    # Built before the claim, and outside the try: a bug here is ours, not
    # the channel's, and must reach Sentry.
    payload = builder(rows)
    board = _claim(channel_id, event)
    if board is None:
        return BUSY
    ids = [row.pk for row in rows]
    try:
        if _send(board, payload, client):
            DiscordChannelForwardingRule.objects.filter(pk__in=ids).update(
                last_posted_at=timezone.now(), last_error=""
            )
    except Exception as error:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Could not update the %s board in channel %s",
            event,
            channel_id,
            exc_info=True,
        )
        DiscordChannelForwardingRule.objects.filter(pk__in=ids).update(
            last_error=delivery_error(error)
        )
    finally:
        DiscordBoard.objects.filter(pk=board.pk).update(sending_at=None)
    return None


def _claim(channel_id: int, event: str) -> DiscordBoard | None:
    DiscordBoard.objects.get_or_create(channel_id=channel_id, event=event)
    with transaction.atomic():
        board = DiscordBoard.objects.select_for_update().get(
            channel_id=channel_id, event=event
        )
        now = timezone.now()
        if board.sending_at and board.sending_at > now - SEND_CLAIM:
            return None
        board.sending_at = now
        board.save(update_fields=["sending_at"])
    return board


def _send(board: DiscordBoard, payload: dict, client) -> bool:
    # The "Updated" footer changes every run; leave it out of the hash.
    stable = dict(payload)
    stable["content"] = UPDATED_FOOTER.sub("", payload.get("content", ""))
    digest = hashlib.sha256(
        json.dumps(stable, sort_keys=True).encode()
    ).hexdigest()
    if board.message_id:
        if board.content_hash == digest:
            return False
        try:
            client.update_message(
                board.channel_id, board.message_id, payload=payload
            )
            _store(board, board.message_id, digest)
            return True
        except HTTPError as error:
            if error.response is None or error.response.status_code != 404:
                raise
            # Someone deleted the message: post a new one.
    _adopt(board, client)
    message = client.create_message(board.channel_id, payload=payload).json()
    _store(board, int(message["id"]), digest)
    return True


def _store(board: DiscordBoard, message_id: int, digest: str) -> None:
    board.message_id = message_id
    board.content_hash = digest
    board.save(update_fields=["message_id", "content_hash", "updated_at"])


def _adopt(board: DiscordBoard, client) -> None:
    if board.event not in ADOPT_HEADERS:
        return
    bot_id = str(client.get_current_user()["id"])
    for message in client.get_messages(board.channel_id):
        if str(message["author"]["id"]) == bot_id and is_old_board(
            board.event, message["content"]
        ):
            client.delete_message(board.channel_id, message["id"])


def _remove(channel_id: int, event: str, client):
    if not DiscordBoard.objects.filter(
        channel_id=channel_id, event=event
    ).exists():
        return None
    # Not under a sender's feet: its new message would be left behind.
    board = _claim(channel_id, event)
    if board is None:
        return BUSY
    if board.message_id:
        try:
            client.delete_message(channel_id, board.message_id)
        except HTTPError as error:
            status = getattr(error.response, "status_code", None)
            # 403 or 404: gone, or no longer ours to remove.
            if status not in (403, 404):
                logger.warning("Old board %s not removed", board.message_id)
                return _release(board)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning(
                "Old board %s not removed", board.message_id, exc_info=True
            )
            return _release(board)
    board.delete()
    return None


def _release(board: DiscordBoard) -> None:
    DiscordBoard.objects.filter(pk=board.pk).update(sending_at=None)

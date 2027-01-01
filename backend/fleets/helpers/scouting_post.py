"""The one post in Recon's channel for a fleet's scouting requests, and the
reminders up to form-up (docs/fleets/scouting.md).

The "Stored Discord message" pattern (docs/architecture/patterns.md): one
sender at a time, claimed under the row lock, with Discord called outside it.
``run_due`` looks at every fleet that isn't over once a minute, so a change
nobody announced (a new form-up time, a fleet that ended) and an edit that
failed are caught there.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from types import SimpleNamespace

from requests import HTTPError
from django.db import transaction
from django.utils import timezone

from discord.client import DiscordClient
from fleets.helpers import scouting
from fleets.helpers.aar_post import nothing_was_posted
from fleets.helpers.scouting_message import (
    count_open,
    fleet_name,
    layout,
    with_ping,
)
from fleets.models import (
    EveFleet,
    EveFleetScoutPost,
    EveFleetScoutReport,
    EveFleetScoutRequest,
)
from tribes.helpers.publishing import group_role_mention

logger = logging.getLogger(__name__)

# A sender silent for this long has died.
SEND_CLAIM = timedelta(minutes=5)

# Before form-up. The first two go to Recon's channel while a request has no
# scout, the last to each scout without a fresh Local.
DAY_BEFORE = timedelta(hours=24)
HOURS_BEFORE = timedelta(hours=2)
SCOUTS_BEFORE = timedelta(minutes=30)
# A reminder this late is dropped: the workers were down.
GRACE = timedelta(minutes=15)
# No channel reminder this soon after another ping for the fleet.
QUIET = timedelta(hours=1)
# A Local this new needs no reminder.
FRESH = timedelta(minutes=30)


@dataclass
class Send:
    """What the channel needs. ``payload`` None takes the message down, and
    ``move`` posts it again at the bottom."""

    channel_id: int
    payload: dict | None
    digest: str = ""
    move: bool = False
    pings: bool = False


# Keeping the post right


def _wanted(post: EveFleetScoutPost) -> Send | None:
    """What to send, or None while the post is right."""
    fleet = post.eve_fleet
    group = scouting.recon_group()
    silence = scouting.silence(fleet)
    current = group.effective_discord_channel_id if group else None
    over = scouting.is_over(fleet)
    due = post.ping_due_at is not None and not over and not silence
    if due and post.ping_reminds:
        # Discord was down: a reminder hours late is worse than none.
        due = post.ping_due_at > timezone.now() - GRACE
    posted = post.message_id is not None
    if not posted and (silence or over):
        return None
    if silence == "hidden":
        return Send(post.channel_id, None)
    channel_id = post.channel_id if posted and not due else current
    rows = list(fleet.scout_requests.all())
    if due and post.ping_reminds and not count_open(rows):
        # Someone took the last one while the reminder waited.
        due, channel_id = False, post.channel_id if posted else current
    body = layout(
        fleet,
        rows,
        list(
            EveFleetScoutReport.objects.filter(request__eve_fleet=fleet).defer(
                "characters"
            )
        ),
        over=over,
        # The tribe's channel, which more people read, gets no results.
        results=bool(group and group.discord_channel_id == channel_id),
    )
    if body is None:
        return Send(post.channel_id, None) if posted else None
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True).encode()
    ).hexdigest()
    if posted and not due and digest == post.content_hash:
        return None
    mention = group_role_mention(group) if due and group else ""
    waiting = count_open(rows) if due and post.ping_reminds else 0
    return Send(
        channel_id,
        with_ping(body, mention, waiting),
        digest,
        move=posted and due,
        pings=due,
    )


def _left_alone(post: EveFleetScoutPost) -> bool:
    """A failed post waits for the next ask or reminder, but it still goes
    when the fleet turns private, and is finished when it ends."""
    return (
        post.failed
        and not scouting.is_over(post.eve_fleet)
        and scouting.silence(post.eve_fleet) != "hidden"
    )


def _claimed(fleet_id: int, claim) -> tuple[EveFleetScoutPost, Send] | None:
    """The post and what to send, or None when there is nothing for this run
    to do. Under the row's lock."""
    post = (
        EveFleetScoutPost.objects.select_for_update()
        .filter(eve_fleet_id=fleet_id, closed=False)
        .first()
    )
    if post is None or _left_alone(post):
        return None
    if post.sending_at not in (None, claim):
        if post.sending_at > timezone.now() - SEND_CLAIM:
            return None
        if post.message_id is None:
            # A sender died posting it, so it may be up already.
            _give_up(post)
            return None
    send = _wanted(post)
    if send is None:
        EveFleetScoutPost.objects.filter(pk=post.pk).update(
            closed=scouting.is_over(post.eve_fleet), ping_due_at=None
        )
        return None
    return post, send


def sync(fleet_id: int) -> None:
    """Post, edit, move or take down the fleet's post until it is right.

    The sender reads everything again before it lets go, so a change made
    during a send isn't lost.
    """
    claim = None
    try:
        while True:  # ends once a read finds nothing new to send
            with transaction.atomic():
                found = _claimed(fleet_id, claim)
                if found is None:
                    # Under the row's lock: a change after this one finds
                    # nobody sending, and sends itself.
                    _let_go(fleet_id, claim)
                    return
                claim = timezone.now()
                EveFleetScoutPost.objects.filter(pk=found[0].pk).update(
                    sending_at=claim
                )
            if not _send(*found):
                return
    finally:
        _let_go(fleet_id, claim)


def _let_go(fleet_id: int, claim: datetime | None) -> None:
    if claim is not None:
        EveFleetScoutPost.objects.filter(
            eve_fleet_id=fleet_id, sending_at=claim
        ).update(sending_at=None)


def _give_up(post: EveFleetScoutPost) -> None:
    row = EveFleetScoutPost.objects.filter(pk=post.pk)
    # Of a fleet that is over, nothing would ever try again.
    row.update(
        failed=True,
        closed=scouting.is_over(post.eve_fleet),
        sending_at=None,
    )
    # A ping asked for meanwhile is still due.
    row.filter(ping_due_at=post.ping_due_at).update(ping_due_at=None)


def _status(error: Exception) -> int | None:
    return getattr(getattr(error, "response", None), "status_code", None)


def _send(post: EveFleetScoutPost, send: Send) -> bool:
    """Whether it went through."""
    client = DiscordClient()
    row = EveFleetScoutPost.objects.filter(pk=post.pk)
    creating = False
    try:
        if post.message_id and (send.move or send.payload is None):
            delete_message(client, post.channel_id, post.message_id)
            row.update(message_id=None, content_hash="")
        elif post.message_id:
            try:
                client.update_message(
                    post.channel_id, post.message_id, payload=send.payload
                )
                row.update(content_hash=send.digest)
            except HTTPError as error:
                if _status(error) != 404:
                    raise
                # Someone deleted it: the next round posts a new one.
                row.update(message_id=None, content_hash="")
        if send.payload is None or (post.message_id and not send.move):
            return True
        creating = True
        made = client.create_message(
            send.channel_id, payload=send.payload
        ).json()
        stored = row.update(
            channel_id=send.channel_id,
            message_id=int(made["id"]),
            content_hash=send.digest,
            **({"pinged_at": timezone.now()} if send.pings else {}),
        )
        creating = False
        if not stored:
            # The fleet was deleted meanwhile.
            delete_message(client, send.channel_id, int(made["id"]))
            return False
        # A ping asked for meanwhile is still due.
        row.filter(ping_due_at=post.ping_due_at).update(ping_due_at=None)
    except Exception as error:  # pylint: disable=broad-exception-caught
        # expected: run_due tries again within a minute, or it is given up.
        _failed(post, error, creating=creating)
        return False
    return True


def _failed(
    post: EveFleetScoutPost, error: Exception, *, creating: bool
) -> None:
    status = _status(error)
    refused = status is not None and 400 <= status < 500 and status != 429
    if refused or (creating and not nothing_was_posted(error)):
        logger.error(
            "Could not send the scouting post of fleet %s",
            post.eve_fleet_id,
            exc_info=error,
        )
        _give_up(post)
        return
    logger.warning(
        "The scouting post of fleet %s waits for Discord",
        post.eve_fleet_id,
        exc_info=error,
    )


def delete_message(client, channel_id: int, message_id: int) -> None:
    try:
        client.delete_message(channel_id, message_id)
    except HTTPError as error:
        # Gone, or in a channel the bot lost: not ours to remove any more.
        if _status(error) not in (403, 404):
            raise


# Every minute


def run_due() -> None:
    """Remind whoever is due, and queue the posts that aren't right."""
    # Imported here: the tasks import fleet helpers.
    # pylint: disable-next=import-outside-toplevel
    from fleets.tasks import sync_scout_post

    # The FC moved a fleet that had ended by its time.
    EveFleetScoutPost.objects.filter(
        closed=True, eve_fleet__in=scouting.running_fleets()
    ).update(closed=False, failed=False)
    posts = EveFleetScoutPost.objects.filter(closed=False).select_related(
        "eve_fleet__created_by"
    )
    for post in posts:
        try:
            _remind(post)
            post.refresh_from_db()
            if not _left_alone(post) and (
                scouting.is_over(post.eve_fleet) or _wanted(post)
            ):
                sync_scout_post.delay(post.eve_fleet_id)
        except Exception:  # pylint: disable=broad-exception-caught
            # expected: one fleet must not cost the others their reminders.
            logger.exception(
                "Scouting post of fleet %s not looked after",
                post.eve_fleet_id,
            )


def _due(post: EveFleetScoutPost, field: str, before: timedelta) -> bool:
    """Whether this reminder's moment has come, once for each form-up time.
    One that had passed when the FC first asked isn't sent."""
    start, now = post.eve_fleet.start_time, timezone.now()
    moment = start - before
    if not moment <= now < moment + GRACE or post.created_at > moment:
        return False
    return bool(
        EveFleetScoutPost.objects.filter(pk=post.pk)
        .exclude(**{field: start})
        .update(**{field: start})
    )


def _remind(post: EveFleetScoutPost) -> None:
    fleet = post.eve_fleet
    if scouting.is_over(fleet):
        return
    channel = _due(post, "day_reminded_for", DAY_BEFORE) or _due(
        post, "hours_reminded_for", HOURS_BEFORE
    )
    scouts = _due(post, "scouts_reminded_for", SCOUTS_BEFORE)
    if not channel and not scouts:
        return
    asked = list(fleet.scout_requests.select_related("taken_by"))
    _free_from_leavers(fleet, asked)
    if channel:
        _remind_channel(post, asked)
    if scouts:
        _remind_scouts(fleet, asked)


def _free_from_leavers(
    fleet: EveFleet, rows: list[EveFleetScoutRequest]
) -> None:
    """A request held by someone who left Recon, or can't see the fleet any
    more, opens again."""
    # Imported here: the endpoints import fleet helpers.
    # pylint: disable-next=import-outside-toplevel
    from fleets.endpoints.helpers import _fleet_authorized

    left = {
        user
        for user in {row.taken_by for row in rows if row.taken_by}
        if not scouting.can_scout(user)
        or not _fleet_authorized(SimpleNamespace(user=user), fleet)
    }
    for row in rows:
        if row.taken_by in left:
            EveFleetScoutRequest.objects.filter(
                pk=row.pk, taken_by=row.taken_by
            ).update(taken_by=None, active_at=None)
            row.taken_by = None


def _remind_channel(
    post: EveFleetScoutPost, rows: list[EveFleetScoutRequest]
) -> None:
    now = timezone.now()
    if scouting.silence(post.eve_fleet):
        return
    if post.pinged_at and post.pinged_at > now - QUIET:
        return
    if count_open(rows):
        EveFleetScoutPost.objects.filter(pk=post.pk).update(
            ping_due_at=now, ping_reminds=True, failed=False
        )


def _remind_scouts(fleet: EveFleet, rows: list[EveFleetScoutRequest]) -> None:
    # Imported here: the notification types import fleet helpers.
    # pylint: disable-next=import-outside-toplevel
    from notifications.service import notify_user

    now = timezone.now()
    sent: dict[tuple[int, int], datetime] = {}
    for request_id, user_id, at in EveFleetScoutReport.objects.filter(
        request__eve_fleet=fleet
    ).values_list("request_id", "user_id", "created_at"):
        sent[request_id, user_id] = at
    held: dict = {}
    for row in rows:
        if row.taken_by is None:
            continue
        last = sent.get((row.pk, row.taken_by_id))
        if last is None or last <= now - FRESH:
            held.setdefault(row.taken_by, []).append(
                {
                    "name": row.title,
                    "sent_at": int(last.timestamp()) if last else None,
                }
            )
    left = fleet.start_time - now
    for user, waiting in held.items():
        notify_user(
            user,
            "fleets.scout_reminder",
            {
                "fleet_id": fleet.pk,
                "fleet": fleet_name(fleet),
                "minutes": max(1, round(left.total_seconds() / 60)),
                "requests": waiting,
            },
            idempotency_key=(
                f"fleet-scout-reminder:{fleet.pk}:{user.pk}:"
                f"{int(fleet.start_time.timestamp())}"
            ),
        )

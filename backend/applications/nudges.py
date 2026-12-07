"""Nudge stalled corporation applications in their own Discord thread (#3446).

An hourly task reads each pending application's thread. When nobody has
posted for long enough, the bot posts one nudge in the thread. Nothing is
posted anywhere else, and the bot never closes, accepts or rejects anything.

A stalled thread pings both sides: the bot doesn't guess whose turn it is,
because a recruiter's "sit tight" and a question to the applicant look the
same. The one exception is a thread where no recruiter has posted yet, which
is always the recruiters' move, so that first nudge pings them alone.

The quiet stretch starts at ``quiet_since``: the later of the last person's
message, the application (or its latest transfer) and the end of a pause.
Each step is posted at most once per quiet stretch (``ApplicationNudge``'s
unique constraint), so a run that repeats, overlaps or retries never pings a
thread twice for the same stall. Any message from a person starts a new
stretch.

| When | Step | Pings |
| --- | --- | --- |
| 24h quiet, no recruiter has posted yet | ``no_reply`` | Recruiters |
| 48h quiet | ``quiet`` | Applicant and recruiters |
| 3 days after that nudge, still quiet | ``still_quiet`` | Applicant and recruiters |
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

import requests
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from discord.client import DiscordClient
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCorporation

from .discord import recruiter_role_id
from .joined import pending_applications_of_members
from .models import ApplicationNudge, EveCorporationApplication

logger = logging.getLogger(__name__)

NO_REPLY_AFTER = timedelta(hours=24)
QUIET_AFTER = timedelta(hours=48)
STILL_QUIET_AFTER = timedelta(days=3)

# Discord's maximum page. A thread with more messages than this and no
# recruiter reply among them counts as one a recruiter has replied in.
MESSAGE_PAGE = 100
# Messages people type: DEFAULT and REPLY. Joins, pins and thread notices
# are not someone taking their turn.
PERSON_MESSAGE_TYPES = (0, 19)

# Thread deleted by hand, or the bot can't see it.
GONE_STATUSES = (403, 404)


@dataclass(frozen=True)
class ThreadState:
    """How long a thread has been quiet, and whether a recruiter has posted."""

    quiet_since: datetime
    recruiter_replied: bool


def _person_messages(messages: list[dict]) -> list[tuple[datetime, str]]:
    """(posted at, author id) for messages people posted, newest first."""
    result = []
    for message in messages:
        author = message.get("author") or {}
        if (
            author.get("bot")
            or message.get("type") not in PERSON_MESSAGE_TYPES
        ):
            continue
        posted_at = parse_datetime(message.get("timestamp") or "")
        if posted_at is None:
            continue
        result.append((posted_at, str(author.get("id"))))
    result.sort(key=lambda item: item[0], reverse=True)
    return result


def thread_state(
    application: EveCorporationApplication,
    messages: list[dict],
    applicant_discord_id: str,
    now: datetime,
) -> ThreadState:
    """When the thread went quiet, from its latest messages.

    The recruiter clock starts at the application, or at its latest transfer
    to another corporation: until someone other than the applicant posts
    after that, the receiving corporation hasn't replied yet. A pause that
    has ended starts a fresh quiet stretch, so nobody is pinged the moment
    it ends for the time it covered.
    """
    started_at = max(
        application.created_at,
        application.transferred_at or application.created_at,
    )
    people = _person_messages(messages)
    recruiter_replied = any(
        author != applicant_discord_id and posted_at > started_at
        for posted_at, author in people
    ) or (len(messages) >= MESSAGE_PAGE)

    quiet_since = started_at
    if people and people[0][0] > started_at:
        quiet_since = people[0][0]

    paused_until = application.nudges_paused_until
    if paused_until and quiet_since < paused_until <= now:
        quiet_since = paused_until
    return ThreadState(quiet_since, recruiter_replied)


def due_step(
    state: ThreadState, sent: dict[str, datetime], now: datetime
) -> str | None:
    """The step to post now, or None. `sent` maps each step already posted
    in this quiet stretch to when it was posted.

    A thread already past 48h quiet gets the ``quiet`` nudge, not the
    recruiters-only one first, so a backlog thread is pinged once, not twice
    an hour apart.
    """
    quiet_for = now - state.quiet_since
    if ApplicationNudge.STEP_QUIET in sent:
        if ApplicationNudge.STEP_STILL_QUIET in sent:
            return None
        if now - sent[ApplicationNudge.STEP_QUIET] >= STILL_QUIET_AFTER:
            return ApplicationNudge.STEP_STILL_QUIET
        return None
    if quiet_for >= QUIET_AFTER:
        return ApplicationNudge.STEP_QUIET
    if (
        not state.recruiter_replied
        and ApplicationNudge.STEP_NO_REPLY not in sent
        and quiet_for >= NO_REPLY_AFTER
    ):
        return ApplicationNudge.STEP_NO_REPLY
    return None


def _waited(since: datetime, now: datetime) -> str:
    hours = int((now - since).total_seconds() // 3600)
    if hours < 48:
        return f"{hours} hours"
    return f"{hours // 24} days"


def _applicant_name(application) -> str:
    character = user_primary_character(application.user)
    return character.character_name if character else application.user.username


def nudge_payload(
    step: str,
    application: EveCorporationApplication,
    state: ThreadState,
    applicant_discord_id: str,
    now: datetime,
) -> dict:
    """The message for a step. allowed_mentions pings only the applicant and
    the corporation's recruiter role, and only those the step is for."""
    name = _applicant_name(application)
    waited = _waited(state.quiet_since, now)
    corporation = EveCorporation.objects.filter(
        corporation_id=application.corporation_id
    ).first()
    role_id = recruiter_role_id(corporation)
    role_mention = f"<@&{role_id}> " if role_id else ""
    roles = [str(role_id)] if role_id else []

    if step == ApplicationNudge.STEP_NO_REPLY:
        return {
            "content": (
                f"{role_mention}No recruiter has replied to {name} yet "
                f"({waited})."
            ),
            "allowed_mentions": {"parse": [], "roles": roles},
        }

    if step == ApplicationNudge.STEP_QUIET:
        text = (
            f"No one has posted here in {waited}. {name}, recruiters: "
            "what's the next step?"
        )
    else:
        text = (
            f"Still quiet after {waited}. Recruiters: close this application "
            "if it's done, or post an update."
        )
    return {
        "content": f"<@{applicant_discord_id}> {role_mention}{text}",
        "allowed_mentions": {
            "parse": [],
            "users": [applicant_discord_id],
            "roles": roles,
        },
    }


def nudge_candidates():
    """Pending applications with a thread and no active pause. Applicants
    who have already joined in game are left out: the join task accepts
    them on its next run, and they need no nudge meanwhile."""
    now = timezone.now()
    joined = pending_applications_of_members().values_list("pk", flat=True)
    return (
        EveCorporationApplication.objects.filter(
            status="pending", discord_thread_id__isnull=False
        )
        .exclude(nudges_paused_until__gt=now)
        .exclude(pk__in=list(joined))
        .select_related("user", "user__discord_user")
        .order_by("id")
    )


def _applicant_discord_id(application) -> str | None:
    try:
        return str(application.user.discord_user.id)
    except Exception:  # pylint: disable=broad-exception-caught
        # expected: the applicant has no linked Discord account
        return None


def nudge_application(
    application: EveCorporationApplication,
    client: DiscordClient,
    now: datetime | None = None,
) -> str | None:
    """Post the due nudge in one application's thread. Returns the step
    posted, or None."""
    now = now or timezone.now()
    applicant_discord_id = _applicant_discord_id(application)
    if applicant_discord_id is None:
        return None
    thread_id = application.discord_thread_id

    try:
        channel = client.get_channel(thread_id)
    except requests.HTTPError as error:
        status = getattr(error.response, "status_code", None)
        if status not in GONE_STATUSES:
            raise
        # Deleted by hand, or the bot lost access: nothing to nudge.
        logger.warning(
            "Application %s: thread %s answered %s; no nudge",
            application.pk,
            thread_id,
            status,
        )
        return None
    if (channel.get("thread_metadata") or {}).get("locked"):
        # Closed by a decision or by hand: leave it shut.
        return None
    messages = client.get_messages(thread_id, limit=MESSAGE_PAGE)
    state = thread_state(application, messages, applicant_discord_id, now)
    sent = dict(
        ApplicationNudge.objects.filter(
            application=application, quiet_since=state.quiet_since
        ).values_list("step", "created_at")
    )
    step = due_step(state, sent, now)
    if step is None:
        return None

    # Claim the step before posting: a second run racing this one fails the
    # unique constraint instead of pinging again.
    try:
        with transaction.atomic():
            ApplicationNudge.objects.create(
                application=application,
                step=step,
                quiet_since=state.quiet_since,
                corporation_id=application.corporation_id,
            )
    except IntegrityError:
        return None
    # The claim stays even if the post fails: Discord may have accepted a
    # post that timed out, and a lost nudge is better than a second ping.
    client.create_message(
        channel_id=thread_id,
        payload=nudge_payload(
            step, application, state, applicant_discord_id, now
        ),
    )
    logger.info(
        "Application %s: posted the %s nudge (quiet since %s)",
        application.pk,
        step,
        state.quiet_since,
    )
    return step


def nudge_stalled_applications() -> dict[str, int]:
    """Check every candidate thread once. One thread's failure doesn't stop
    the rest. Returns how many of each step were posted."""
    client = DiscordClient()
    posted: dict[str, int] = {}
    for application in nudge_candidates().iterator():
        try:
            step = nudge_application(application, client)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception(
                "Could not check application %s for a stall nudge",
                application.pk,
            )
            continue
        if step:
            posted[step] = posted.get(step, 0) + 1
    return posted

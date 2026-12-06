"""Nudge stalled corporation applications in their own Discord thread (#3446).

An hourly task reads each pending application's thread and works out whose
turn it is from the last message a person (not a bot) posted: the applicant
means recruiters are up; anyone else means the applicant is. When a side has
been quiet long enough, the bot posts one nudge in the thread. Nothing is
posted anywhere else, and the bot never closes, accepts or rejects anything.

The quiet stretch starts at ``quiet_since``: the later of the last person's
message, the application (or its latest transfer) and the end of a pause.
Each step is posted at most once per quiet stretch (``ApplicationNudge``'s
unique constraint), so a run that repeats, overlaps or retries never pings a
thread twice for the same stall. Any message from a person starts a new
stretch.

| Waiting on | After | Step |
| --- | --- | --- |
| Recruiters, no reply yet | 24h quiet | ``recruiters`` |
| Recruiters, mid-conversation | 48h quiet | ``recruiters`` |
| Recruiters, still nothing | 48h after that nudge | ``recruiters_again`` |
| Applicant | 48h quiet | ``applicant`` |
| Applicant, still nothing | 5 days after that nudge | ``closable`` |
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

FIRST_REPLY_AFTER = timedelta(hours=24)
RECRUITER_REPLY_AFTER = timedelta(hours=48)
RECRUITER_AGAIN_AFTER = timedelta(hours=48)
APPLICANT_REPLY_AFTER = timedelta(hours=48)
CLOSABLE_AFTER = timedelta(days=5)

# Discord's maximum page. A thread with more messages than this and no
# recruiter reply among them counts as mid-conversation (the longer wait).
MESSAGE_PAGE = 100
# Messages people type: DEFAULT and REPLY. Joins, pins and thread notices
# are not someone taking their turn.
PERSON_MESSAGE_TYPES = (0, 19)

# Thread deleted by hand, or the bot can't see it.
GONE_STATUSES = (403, 404)

WAITING_ON_RECRUITERS = "recruiters"
WAITING_ON_APPLICANT = "applicant"


@dataclass(frozen=True)
class ThreadState:
    """Whose turn it is in a thread, and since when."""

    waiting_on: str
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
    """Whose turn it is, from the thread's latest messages.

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

    last_at, last_author = people[0] if people else (None, None)
    if last_at is None or last_at <= started_at:
        # Nobody has posted since the application or transfer.
        waiting_on = WAITING_ON_RECRUITERS
        quiet_since = started_at
    else:
        waiting_on = (
            WAITING_ON_RECRUITERS
            if last_author == applicant_discord_id
            else WAITING_ON_APPLICANT
        )
        quiet_since = last_at

    paused_until = application.nudges_paused_until
    if paused_until and quiet_since < paused_until <= now:
        quiet_since = paused_until
    return ThreadState(waiting_on, quiet_since, recruiter_replied)


def due_step(
    state: ThreadState, sent: dict[str, datetime], now: datetime
) -> str | None:
    """The step to post now, or None. `sent` maps each step already posted
    in this quiet stretch to when it was posted."""
    quiet_for = now - state.quiet_since
    if state.waiting_on == WAITING_ON_RECRUITERS:
        if ApplicationNudge.STEP_RECRUITERS not in sent:
            wait = (
                RECRUITER_REPLY_AFTER
                if state.recruiter_replied
                else FIRST_REPLY_AFTER
            )
            return (
                ApplicationNudge.STEP_RECRUITERS if quiet_for >= wait else None
            )
        if ApplicationNudge.STEP_RECRUITERS_AGAIN in sent:
            return None
        if (
            now - sent[ApplicationNudge.STEP_RECRUITERS]
            >= RECRUITER_AGAIN_AFTER
        ):
            return ApplicationNudge.STEP_RECRUITERS_AGAIN
        return None

    if ApplicationNudge.STEP_APPLICANT not in sent:
        if quiet_for >= APPLICANT_REPLY_AFTER:
            return ApplicationNudge.STEP_APPLICANT
        return None
    if ApplicationNudge.STEP_CLOSABLE in sent:
        return None
    if now - sent[ApplicationNudge.STEP_APPLICANT] >= CLOSABLE_AFTER:
        return ApplicationNudge.STEP_CLOSABLE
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
    """The message for a step. allowed_mentions pings only the one role or
    user the step is for."""
    name = _applicant_name(application)
    waited = _waited(state.quiet_since, now)
    if step == ApplicationNudge.STEP_APPLICANT:
        return {
            "content": (
                f"<@{applicant_discord_id}> The recruiters are waiting on "
                f"your reply here (nothing from you in {waited})."
            ),
            "allowed_mentions": {"parse": [], "users": [applicant_discord_id]},
        }

    corporation = EveCorporation.objects.filter(
        corporation_id=application.corporation_id
    ).first()
    role_id = recruiter_role_id(corporation)
    mention = f"<@&{role_id}> " if role_id else ""
    if (
        step == ApplicationNudge.STEP_RECRUITERS
        and not state.recruiter_replied
    ):
        text = f"No recruiter has replied to {name} yet ({waited})."
    elif step == ApplicationNudge.STEP_RECRUITERS:
        text = f"{name} is waiting for a recruiter's reply ({waited})."
    elif step == ApplicationNudge.STEP_RECRUITERS_AGAIN:
        text = f"Still no reply: {name} has waited {waited} for a recruiter."
    else:
        text = (
            f"{name} hasn't replied in {waited}. This application can be "
            "closed if you're done with it."
        )
    return {
        "content": f"{mention}{text}",
        "allowed_mentions": {
            "parse": [],
            "roles": [str(role_id)] if role_id else [],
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

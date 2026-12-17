"""Background work for the affiliation database (the ``intel`` queue)."""

from __future__ import annotations

import logging

from datetime import timedelta

import requests
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from ratelimit import RateLimitException
from urllib3.exceptions import NewConnectionError

from app.celery import app
from discord.client import DiscordClient
from intel.affiliations import resolve, score, sightings
from intel.affiliations.constants import INVESTIGATIONS_PER_RUN
from intel.affiliations.investigate import investigate
from intel.capitals import sync
from intel.helpers import task_posts
from intel.models import IntelEntity, IntelTask, IntelTaskPost
from intel.services.tasks import SEND_CLAIM, lapse

logger = logging.getLogger(__name__)


@app.task(exclusive=30 * 60)
def collect_intel_sightings() -> dict:
    stats = sightings.collect()
    logger.info("Intel sightings: %s", stats)
    return stats


STUCK_AFTER = timedelta(hours=1)


def requeue_stuck() -> int:
    """Investigations a dead worker left half done go back in the queue."""
    return IntelEntity.objects.filter(
        status=IntelEntity.Status.INVESTIGATING,
        updated_at__lt=timezone.now() - STUCK_AFTER,
    ).update(status=IntelEntity.Status.QUEUED, updated_at=timezone.now())


def next_queued(limit: int = INVESTIGATIONS_PER_RUN) -> list[IntelEntity]:
    return list(
        IntelEntity.objects.filter(status=IntelEntity.Status.QUEUED).order_by(
            "-priority", F("queued_at").asc(nulls_first=True), "-sightings"
        )[:limit]
    )


# About 50 zKill requests a group at ~1 a second: a run takes a few minutes,
# and never overlaps the next.
@app.task(expires=10 * 60, exclusive=20 * 60)
def investigate_queued_groups() -> dict:
    stats = {
        "requeued": requeue_stuck(),
        "investigated": 0,
        "failed": 0,
        "suggested": 0,
    }
    for entity in next_queued():
        result = investigate(entity)
        if result.get("failed"):
            stats["failed"] += 1
            # zKill is down: the rest wait for the next run.
            break
        stats["investigated"] += 1
        score.queue_partners(entity)
        stats["suggested"] += bool(score.score_group(entity))
        resolve.invalidate()
    logger.info("Intel investigations: %s", stats)
    return stats


@app.task(exclusive=60 * 60)
def score_intel_affiliations() -> dict:
    stats = score.score_all()
    logger.info("Intel affiliation scoring: %s", stats)
    return stats


def _nothing_was_posted(error: Exception) -> bool:
    """Whether a failed create surely left no message, and may work later.

    A read timeout, a dropped connection or most 5xx may come after Discord
    made the message, and other refusals (403, 404) will not change.
    """
    if isinstance(error, (RateLimitException, requests.ConnectTimeout)):
        return True
    response = getattr(error, "response", None)
    if response is not None:
        return response.status_code in (429, 503)
    if isinstance(error, requests.ConnectionError) and error.args:
        reason = getattr(error.args[0], "reason", None)
        return isinstance(reason, NewConnectionError)
    return False


# Not deduped: a copy dropped while another runs would lose the newest status.
@app.task(dedupe=False, ignore_result=True)
def sync_intel_task_post(batch: str) -> None:
    """Post the batch's Discord message, or edit it to match its tasks.

    One sync sends at a time: it claims the post (``sending_at``) under the
    row lock and calls Discord outside it. A sync that finds the claim leaves,
    and the sender reads the tasks again before it lets go, so a change made
    during a send is not lost. A failed edit waits for the next change.
    """
    claim, sent = None, None
    while True:  # ends once a read finds nothing new to send
        with transaction.atomic():
            post = _locked_post(batch, claim)
            if post is None:
                return
            current = _payload(post)
            if current is None or current[0] == sent:
                post.sending_at = None
                post.save(update_fields=["sending_at"])
                return
            claim = post.sending_at = timezone.now()
            post.save(update_fields=["sending_at", "channel_id"])
        rendered, payload = current
        if not _send(post, payload):
            break
        sent = rendered
    _release(batch, claim)


def _locked_post(batch: str, claim) -> IntelTaskPost | None:
    """The batch's post, or None when there is nothing for this run to do."""
    post = (
        IntelTaskPost.objects.select_for_update().filter(batch=batch).first()
    )
    if post is None or post.gone:
        return None
    if post.sending_at not in (None, claim):
        if post.sending_at > timezone.now() - SEND_CLAIM:
            return None
        if post.message_id is None:
            # A sender died during the first post, which may have gone
            # through: never post it again.
            post.gone = True
            post.sending_at = None
            post.save(update_fields=["gone", "sending_at"])
            return None
    return post


def _release(batch: str, claim) -> None:
    IntelTaskPost.objects.filter(batch=batch, sending_at=claim).update(
        sending_at=None
    )


def _payload(post: IntelTaskPost) -> tuple[dict, dict] | None:
    """The message as the tasks stand now and what to send for it, or None
    when none should go out."""
    if post.message_id is None:
        # A retry may come days later: ask again where, and whether.
        group = task_posts.alert_group()
        if group is None:
            return None
        post.channel_id = group.effective_discord_channel_id
    tasks = list(
        IntelTask.objects.filter(batch=post.batch)
        .select_related("created_by")
        .order_by("pk")
    )
    if not tasks:
        return None
    rendered = payload = task_posts.render(tasks)
    # A late first post must not ping scouts for work that is gone.
    if post.message_id is None and not any(
        task.status == IntelTask.Status.OPEN for task in tasks
    ):
        payload = {
            **rendered,
            "content": "",
            "allowed_mentions": {"parse": []},
        }
    return rendered, payload


def _send(post: IntelTaskPost, payload: dict) -> bool:
    """Create or edit the message; False when this run should stop trying."""
    row = IntelTaskPost.objects.filter(pk=post.pk)
    try:
        if post.message_id is None:
            response = DiscordClient().create_message(
                post.channel_id, payload=payload
            )
            message_id = int(response.json()["id"])
            row.update(message_id=message_id)
            # Only once saved: a failed write counts as a failed create.
            post.message_id = message_id
        else:
            DiscordClient().update_message(
                post.channel_id, post.message_id, payload=payload
            )
    except Exception as error:  # pylint: disable=broad-exception-caught
        response = getattr(error, "response", None)
        status = getattr(response, "status_code", None)
        if post.message_id is not None and status == 404:
            row.update(gone=True)
            return False
        logger.exception("Could not send intel task post %s", post.batch)
        if post.message_id is None:
            if not _nothing_was_posted(error):
                row.update(gone=True)
            return False
    return True


@app.task(ignore_result=True)
def lapse_intel_tasks() -> None:
    logger.info("Intel task lapse: %s", lapse())


# Each run works for RUN_BUDGET_SECONDS and picks up where the last stopped,
# so affiliation investigations still get the intel queue.
@app.task(expires=10 * 60, exclusive=15 * 60)
def sync_capital_intel() -> dict:
    stats = sync.run()
    logger.info("Capital intel: %s", stats)
    return stats

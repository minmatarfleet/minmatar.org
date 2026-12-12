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
from intel.helpers import task_posts
from intel.models import IntelEntity, IntelTask, IntelTaskPost
from intel.services.tasks import lapse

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

    The row lock makes syncs take turns, so there is one message and the
    last edit holds the newest status.
    """
    with transaction.atomic():
        post = (
            IntelTaskPost.objects.select_for_update()
            .filter(batch=batch)
            .first()
        )
        if post is None or post.gone:
            return
        if post.message_id is None:
            # A retry may come days later: ask again where, and whether.
            group = task_posts.alert_group()
            if group is None:
                return
            post.channel_id = group.effective_discord_channel_id
        # Read after the lock, so a change made while we waited shows.
        tasks = list(
            IntelTask.objects.filter(batch=batch)
            .select_related("created_by")
            .order_by("pk")
        )
        if not tasks:
            return
        payload = task_posts.render(tasks)
        # A late first post must not ping scouts for work that is gone.
        if post.message_id is None and not any(
            task.status == IntelTask.Status.OPEN for task in tasks
        ):
            payload.update(content="", allowed_mentions={"parse": []})
        try:
            if post.message_id is None:
                response = DiscordClient().create_message(
                    post.channel_id, payload=payload
                )
                post.message_id = int(response.json()["id"])
                post.save(update_fields=["channel_id", "message_id"])
            else:
                DiscordClient().update_message(
                    post.channel_id, post.message_id, payload=payload
                )
        except Exception as error:  # pylint: disable=broad-exception-caught
            response = getattr(error, "response", None)
            status = getattr(response, "status_code", None)
            if post.message_id is not None and status == 404:
                post.gone = True
                post.save(update_fields=["gone"])
                return
            logger.exception("Could not send intel task post %s", batch)
            if post.message_id is None and not _nothing_was_posted(error):
                post.gone = True
                post.save(update_fields=["gone"])


@app.task(ignore_result=True)
def lapse_intel_tasks() -> None:
    logger.info("Intel task lapse: %s", lapse())

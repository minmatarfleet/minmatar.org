"""Celery tasks for corporation applications: the Discord forum thread.

The application signals queue these after the save commits, so a slow or
rate-limited Discord never holds the web request that created, accepted or
rejected an application.
"""

import logging

from django.db import transaction

from app.celery import app

from .associate_tickets import finish_ticket, open_ticket, post_update
from .associates import sweep_requests
from .discord import (
    create_application_thread,
    notify_application_accepted,
    notify_application_joined,
    notify_application_rejected,
    notify_application_thread_deleted,
    notify_application_transferred,
)
from .joined import accept_applications_of_members
from .models import EveCorporationApplication
from .nudges import nudge_stalled_applications

logger = logging.getLogger(__name__)

THREAD_CREATE_MAX_RETRIES = 3

DECISION_NOTIFIERS = {
    "accepted": notify_application_accepted,
    "rejected": notify_application_rejected,
    # Accepted because the applicant joined in game (applications.joined).
    "joined": notify_application_joined,
}


def _ensure_application_thread(application_id: int, status: str):
    """The application with its forum thread, creating the thread if needed.

    The row lock stops two queued tasks for the same application from
    opening two threads. Returns None when the application no longer exists.
    No thread is opened for a pending save of an application that has since
    been decided without one (accepted on joining): it would ping the
    applicant and recruiters about a closed application, and stay open.
    """
    with transaction.atomic():
        application = (
            EveCorporationApplication.objects.select_for_update()
            .filter(pk=application_id)
            .first()
        )
        if application is None or application.discord_thread_id is not None:
            return application
        if status == "pending" and application.status != "pending":
            return application
        thread_id = create_application_thread(application)
        # update(), not save(): saving would fire post_save and queue again.
        EveCorporationApplication.objects.filter(pk=application_id).update(
            discord_thread_id=thread_id
        )
        application.discord_thread_id = thread_id
        return application


@app.task(bind=True, max_retries=THREAD_CREATE_MAX_RETRIES)
def sync_application_thread_task(self, application_id: int, status: str):
    """Open the application's forum thread if it has none, then post the
    accepted/rejected notice for `status` (the status the save had)."""
    try:
        application = _ensure_application_thread(application_id, status)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Could not create the Discord thread for application %s",
            application_id,
        )
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=60 * 2**self.request.retries)
        return
    if application is None:
        logger.warning(
            "Application %s no longer exists; no Discord thread update",
            application_id,
        )
        return

    notify = DECISION_NOTIFIERS.get(status)
    if notify is None:
        return
    try:
        notify(application)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Could not post the %s notice for application %s",
            status,
            application_id,
        )


@app.task()
def close_deleted_application_thread_task(discord_thread_id: int):
    """Post the deleted notice in the thread of an application that is gone,
    and close the thread."""
    try:
        notify_application_thread_deleted(discord_thread_id)
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.error("Error closing discord thread: %s", e)


@app.task()
def notify_application_transferred_task(
    application_id: int,
    previous_corporation_id: int,
    transferred_by_username: str,
):
    """Rename the forum thread and announce a transfer, off the request."""
    application = EveCorporationApplication.objects.filter(
        pk=application_id
    ).first()
    if application is None:
        logger.warning(
            "Application %s no longer exists; no transfer notice",
            application_id,
        )
        return
    try:
        notify_application_transferred(
            application,
            previous_corporation_id=previous_corporation_id,
            transferred_by_username=transferred_by_username,
        )
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Could not post the transfer notice for application %s",
            application_id,
        )


@app.task()
def accept_applications_of_members_task():
    """Accept pending applications whose applicant joined the corporation,
    and post the joined notice in each forum thread.

    An application without a thread gets none: opening one now would ping
    the applicant and the recruiters about an application that is closed.
    """
    accepted = accept_applications_of_members()
    with_thread = EveCorporationApplication.objects.filter(
        pk__in=accepted, discord_thread_id__isnull=False
    ).values_list("pk", flat=True)
    for application_id in with_thread:
        # The application is already accepted, so a lost notice is never
        # retried; keep queueing the rest.
        try:
            sync_application_thread_task.delay(application_id, "joined")
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception(
                "Could not queue the joined notice for application %s",
                application_id,
            )


# Hourly; a run reads two Discord endpoints per open thread (~15 threads).
NUDGE_RUN_SECONDS = 30 * 60


@app.task(expires=NUDGE_RUN_SECONDS, exclusive=NUDGE_RUN_SECONDS)
def nudge_stalled_applications_task():
    """Post the due stall nudge in each pending application's own Discord
    thread (applications.nudges). Each step is recorded, so a repeated or
    overlapping run never pings a thread twice for the same stall."""
    posted = nudge_stalled_applications()
    if posted:
        logger.info("Application stall nudges posted: %s", posted)


@app.task(bind=True, max_retries=THREAD_CREATE_MAX_RETRIES, exclusive=5 * 60)
def open_associate_ticket_task(self, request_id: int):
    """Open the help ticket of a corporation joining Associates. What a
    failed run already did is saved, so a retry carries on from there."""
    try:
        open_ticket(request_id)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.exception("Could not open associate ticket %s", request_id)
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=15 * 2**self.request.retries)


@app.task(bind=True, max_retries=THREAD_CREATE_MAX_RETRIES)
def update_associate_ticket_task(
    self, request_id: int, event: str, posted: bool = False
):
    """Post what happened in the ticket, then close it when it is over.
    ``posted`` keeps a retry from saying it twice."""
    try:
        if not posted:
            post_update(request_id, event)
            posted = True
        finish_ticket(request_id)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.exception("Could not update associate ticket %s", request_id)
        if self.request.retries < self.max_retries:
            raise self.retry(
                exc=exc,
                args=(request_id, event, posted),
                countdown=15 * 2**self.request.retries,
            )


@app.task(expires=30 * 60, exclusive=10 * 60)
def sweep_associate_requests_task():
    """Finish the Associates requests nobody pressed a button for."""
    counts = sweep_requests()
    if any(counts.values()):
        logger.info("Associate requests swept: %s", counts)

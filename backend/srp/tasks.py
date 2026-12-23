"""Celery tasks for ship reimbursement."""

from __future__ import annotations

import logging
from random import randint

from django.utils import timezone

from app.celery import app
from fleets.helpers.fleet_mail import (
    REASON_SPAM,
    SPAM_BACKOFF_SECONDS,
    backoff_seconds,
)
from srp.coverage import refresh_typical_values
from srp.helpers import (
    DecisionMailFailed,
    decision_mailed_since,
    send_decision_notification,
)
from srp.models import EveFleetShipReimbursement

logger = logging.getLogger(__name__)

# Decisions come in batches, so their blocked mails would all retry in the
# same second and be blocked again: spread them out.
SPREAD_SECONDS = 5 * 60


def decision_mail_wait(attempt: int) -> int:
    """Seconds before the given retry (1 is the first) of a blocked mail."""
    return backoff_seconds(REASON_SPAM, attempt) + randint(0, SPREAD_SECONDS)


def queue_decision_mail(reimbursement: EveFleetShipReimbursement) -> None:
    """Send this decision's mail later: EVE's spam limit blocked it now."""
    send_blocked_decision_mail.apply_async(
        args=[
            reimbursement.pk,
            reimbursement.status,
            timezone.now().timestamp(),
        ],
        countdown=decision_mail_wait(1),
    )


@app.task(bind=True, max_retries=len(SPAM_BACKOFF_SECONDS))
def send_blocked_decision_mail(
    self, reimbursement_id: int, status: str, queued_at: float
):
    """Send a decision mail EVE's spam limit blocked, waiting longer each time.

    Only that and ESI's rate limit are retried: after any other error the mail may have
    gone out. Does nothing once the decision has changed, or once the pilot
    has been mailed another way since ``queued_at``.
    """
    reimbursement = EveFleetShipReimbursement.objects.filter(
        pk=reimbursement_id, status=status
    ).first()
    if reimbursement is None:
        return "decision changed"
    if decision_mailed_since(reimbursement_id, queued_at):
        return "already mailed"
    try:
        send_decision_notification(
            reimbursement,
            reason=(
                reimbursement.denial_reason if status == "rejected" else ""
            ),
        )
    except DecisionMailFailed as err:
        if err.held_back and self.request.retries < self.max_retries:
            raise self.retry(
                countdown=decision_mail_wait(self.request.retries + 2)
            )
        logger.error(
            "SRP decision mail failed for reimbursement %s: %s",
            reimbursement_id,
            err,
        )
        return "failed"
    return "sent"


@app.task(exclusive=30 * 60)
def refresh_srp_coverage():
    """What each ship SRP pays for is worth, for the share it covers."""
    return refresh_typical_values()

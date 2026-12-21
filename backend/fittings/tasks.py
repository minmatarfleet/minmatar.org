import logging

from django.contrib.auth import get_user_model

from app.celery import app
from fittings.helpers.notifications import (
    _send_dm,
    build_daily_reminder_message,
)
from fittings.helpers.permissions import (
    can_approve_doctrine_request,
    can_approve_fitting_request,
)
from fittings.models import (
    ChangeRequestStatus,
    EveDoctrineChangeRequest,
    EveFittingChangeRequest,
)
from fittings.revisions import record_missed, verify

logger = logging.getLogger(__name__)

user_model = get_user_model()


@app.task
def send_pending_change_request_reminders():
    pending_doctrine = EveDoctrineChangeRequest.objects.filter(
        status=ChangeRequestStatus.PENDING
    )
    pending_fitting = EveFittingChangeRequest.objects.filter(
        status=ChangeRequestStatus.PENDING
    )

    for user in user_model.objects.filter(is_active=True):
        doctrine_count = sum(
            1
            for req in pending_doctrine
            if can_approve_doctrine_request(user, req.tier)
        )
        fitting_count = sum(
            1
            for req in pending_fitting
            if can_approve_fitting_request(user, req.tier)
        )
        if doctrine_count or fitting_count:
            _send_dm(
                user,
                build_daily_reminder_message(
                    user, doctrine_count, fitting_count
                ),
            )


@app.task
def check_change_history():
    """Record changes the site's code didn't see, and check that no stored
    version of a fitting or doctrine was edited or removed."""
    problems, latest = verify()
    if problems:
        logger.error(
            "Fitting and doctrine history was altered: %s",
            "; ".join(problems[:20]),
        )
    missed = record_missed(latest)
    if missed:
        logger.warning(
            "%s fittings or doctrines were changed outside the site's code",
            missed,
        )
    return {"problems": len(problems), "missed": missed}

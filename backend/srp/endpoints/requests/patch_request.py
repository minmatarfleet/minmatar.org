"""PATCH /{int:request_id} — update SRP request status."""

import logging

from django.db import transaction
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from onboarding.srp_gate import require_current_srp_onboarding
from srp.endpoints.requests.helpers import (
    OWN_REQUEST_DETAIL,
    already,
    can_fleet_deny,
    can_update,
)
from srp.endpoints.requests.schemas import SrpPatchResult, UpdateSrpRequest
from srp.helpers import (
    DecisionMailFailed,
    notify_fleet_denial,
    send_decision_notification,
)
from srp.models import EveFleetShipReimbursement
from srp.tasks import queue_decision_mail

logger = logging.getLogger(__name__)

FLEET_DENIAL_REASON_MIN_LENGTH = 10

PATH = "/{int:request_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: SrpPatchResult,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "description": (
        "Update an SRP request. Owners may withdraw a pending request; "
        "srp.change_evefleetshipreimbursement may set any status. A "
        "rejection needs a reason (400 without one), which goes in the "
        "pilot's rejection mail. The FC of a fleet (srp.fleet_deny, and the "
        "fleet is one they created) may only reject a pending request, with "
        "a reason of 10 to 500 characters; they can never approve. "
        "Approving or rejecting again, or turning down a paid request, "
        "answers 400 with who did it."
    ),
}


def _check_non_processor(user, reimbursement, status: str, reason: str):
    """What a pilot or an FC (not an SRP processor) may do to a request.

    Returns (error, fleet_denial): an error response, or whether this is the
    FC's rejection. Owners may withdraw a pending request; the FC of a fleet
    they created may reject a pending one with a reason, never approve
    (FLT-61/62); everything else is refused.
    """
    if status == "withdrawn" and reimbursement.user_id == user.id:
        # A decided request stays decided: withdrawing it would let the
        # same killmail be filed (and paid) again.
        if reimbursement.status != "pending":
            return (
                403,
                {"detail": "Only a pending request can be withdrawn"},
            ), False
        return None, False
    if status == "rejected" and can_fleet_deny(user, reimbursement):
        if reimbursement.status != "pending":
            return (
                403,
                {"detail": "Only a pending request can be rejected"},
            ), False
        if len(reason) < FLEET_DENIAL_REASON_MIN_LENGTH:
            return (
                400,
                {
                    "detail": (
                        "Enter a reason of at least "
                        f"{FLEET_DENIAL_REASON_MIN_LENGTH} characters."
                    )
                },
            ), False
        return None, True
    return (403, {"detail": "Permission denied"}), False


def _queued_for_later(reimbursement) -> bool:
    """Queue a mail EVE's spam limit blocked. False if the broker is down."""
    try:
        queue_decision_mail(reimbursement)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Could not queue the SRP decision mail for reimbursement %s",
            reimbursement.pk,
        )
        return False
    logger.info(
        "SRP decision mail for reimbursement %s blocked as spam, sending later",
        reimbursement.pk,
    )
    return True


def _send_decision_mail(reimbursement, reason: str) -> str:
    """The pilot's decision mail; its outcome for the response."""
    if reimbursement.status not in ["approved", "rejected"]:
        return "N/A"
    try:
        send_decision_notification(
            reimbursement,
            reason=reason if reimbursement.status == "rejected" else "",
        )
        return "Success"
    except DecisionMailFailed as err:
        if err.held_back and _queued_for_later(reimbursement):
            return "Queued"
        # The decision is saved; only the mail failed, and ESI said why.
        logger.error(
            "SRP decision mail failed for reimbursement %s: %s",
            reimbursement.pk,
            err,
        )
        return f"Error sending mail: {err}"
    except Exception as err:  # pylint: disable=broad-exception-caught
        logger.exception(
            "SRP decision mail failed for reimbursement %s",
            reimbursement.pk,
        )
        return f"Error sending mail: {err}"


def _own_request_denied(user, reimbursement, payload):
    """The 403 when a processor decides their own request, or None.

    Someone else decides a processor's own request; they may only withdraw
    it while it is pending. Superusers are exempt.
    """
    if (
        reimbursement.user_id == user.id
        and (
            payload.status != "withdrawn" or reimbursement.status != "pending"
        )
        and not user.is_superuser
    ):
        return 403, {"detail": OWN_REQUEST_DETAIL}
    return None


def _already_decided(user, reimbursement, status: str):
    """The 400 when someone else got there first, or None.

    Deciding the same again, from a tab left open, would mail the pilot a
    second time. A paid claim can't be turned down or withdrawn: the loss
    could then be claimed, and paid, again. Only the SRP team is told who.
    """
    team = can_use_feature(user, "srp.process")
    if reimbursement.paid_at and status in ("rejected", "withdrawn"):
        detail = already("paid", reimbursement.paid_by if team else None)
    elif status == reimbursement.status == "approved":
        detail = already("approved", reimbursement.approved_by)
    elif status == reimbursement.status == "rejected":
        detail = already("rejected", reimbursement.denied_by)
    else:
        return None
    return 400, {"detail": detail}


def _replaced(reimbursement, status: str):
    """The 400 when approving a claim the pilot has submitted again, or None.

    A rejected loss can be claimed again; approving both would pay it twice.
    """
    if (
        status == "approved"
        and EveFleetShipReimbursement.objects.filter(
            killmail_id=reimbursement.killmail_id,
            status__in=("pending", "approved"),
        )
        .exclude(id=reimbursement.id)
        .exists()
    ):
        return 400, {"detail": "This killmail has another claim"}
    return None


def _apply_decision(user, reimbursement, status: str, reason: str) -> None:
    """A processor's or owner's status change, with the denial record."""
    old_status = reimbursement.status
    reimbursement.status = status
    if status == "approved" and old_status != "approved":
        reimbursement.approved_at = timezone.now()
        reimbursement.approved_by = user
    if status == "rejected" and old_status != "rejected":
        reimbursement.denied_by = user
        reimbursement.denied_at = timezone.now()
        reimbursement.denial_reason = reason
        reimbursement.denial_reversed_by = None
        reimbursement.denial_reversed_at = None
    elif old_status == "rejected" and status != "rejected":
        # A processor undoing a denial: kept on the row, with who reversed it.
        reimbursement.denial_reversed_by = user
        reimbursement.denial_reversed_at = timezone.now()
    reimbursement.save()


def _decide(request, request_id: int, payload: UpdateSrpRequest):
    """Check and save under a row lock; returns (error, reimbursement,
    fleet_denial, reason)."""
    reimbursement = (
        EveFleetShipReimbursement.objects.select_for_update()
        .filter(id=request_id)
        .first()
    )
    if not reimbursement:
        return (
            (404, {"detail": "Reimbursement does not exist"}),
            None,
            False,
            "",
        )

    if not can_update(request.user, reimbursement):
        return (
            (
                403,
                {
                    "detail": "User missing permission "
                    "srp.change_evefleetshipreimbursement"
                },
            ),
            None,
            False,
            "",
        )

    denied = require_current_srp_onboarding(request)
    if denied:
        return denied, None, False, ""

    reason = (payload.reason or "").strip()
    fleet_denial = False
    # The same check as helpers.is_srp_processor, named here so tests stub it.
    if can_use_feature(request.user, "srp.process"):
        denied = _own_request_denied(request.user, reimbursement, payload)
        if denied:
            return denied, None, False, ""
    else:
        error, fleet_denial = _check_non_processor(
            request.user, reimbursement, payload.status, reason
        )
        if error:
            return error, None, False, ""

    if payload.status == "rejected" and not reason:
        return (
            (400, {"detail": "Enter a reason to reject this request."}),
            None,
            False,
            "",
        )

    refused = _already_decided(
        request.user, reimbursement, payload.status
    ) or _replaced(reimbursement, payload.status)
    if refused:
        return refused, None, False, ""

    if fleet_denial:
        # Conditional update: two decisions at once cannot both win.
        won = EveFleetShipReimbursement.objects.filter(
            id=reimbursement.id, status="pending"
        ).update(
            status="rejected",
            denied_by=request.user,
            denied_at=timezone.now(),
            denial_reason=reason,
            denial_reversed_by=None,
            denial_reversed_at=None,
            updated_at=timezone.now(),
        )
        if not won:
            return (
                (403, {"detail": "Only a pending request can be rejected"}),
                None,
                False,
                "",
            )
        reimbursement.refresh_from_db()
        return None, reimbursement, True, reason

    _apply_decision(request.user, reimbursement, payload.status, reason)
    return None, reimbursement, False, reason


def patch_srp_request(request, request_id: int, payload: UpdateSrpRequest):
    if not EveFleetShipReimbursement.objects.filter(id=request_id).exists():
        return 404, {"detail": "Reimbursement does not exist"}

    # The row is locked from the status check to the save, so a withdrawal
    # and a decision on the same request cannot both succeed.
    with transaction.atomic():
        error, reimbursement, fleet_denial, reason = _decide(
            request, request_id, payload
        )
    if error:
        return error

    if fleet_denial:
        logger.info(
            "SRP request %s rejected by FC user %s",
            reimbursement.pk,
            request.user.pk,
        )
        notify_fleet_denial(reimbursement)
        return SrpPatchResult(
            database_update_status="Success", evemail_status="N/A"
        )

    mail_result = _send_decision_mail(reimbursement, reason)

    return SrpPatchResult(
        database_update_status="Success",
        evemail_status=mail_result,
    )

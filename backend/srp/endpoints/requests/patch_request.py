"""PATCH /{int:request_id} — update SRP request status."""

import logging

from groups.helpers.feature_access import can_use_feature
from django.db import transaction
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from onboarding.srp_gate import require_current_srp_onboarding
from srp.endpoints.requests.helpers import can_update
from srp.endpoints.requests.schemas import SrpPatchResult, UpdateSrpRequest
from srp.helpers import DecisionMailFailed, send_decision_notification
from srp.models import EveFleetShipReimbursement

logger = logging.getLogger(__name__)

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
        "pilot's rejection mail."
    ),
}


def _is_decided(reimbursement) -> bool:
    """True when the request is already decided, so it cannot be withdrawn."""
    return reimbursement.status != "pending"


def _decision_denied(user, reimbursement, payload):
    """The 403 for a status change this user may not make, or None."""
    if not can_use_feature(user, "srp.process"):
        if payload.status != "withdrawn":
            return 403, {"detail": "Permission denied"}
        # A decided request stays decided: withdrawing it would let the
        # same killmail be filed (and paid) again.
        if reimbursement.status != "pending":
            return 403, {"detail": "Only a pending request can be withdrawn"}
    elif (
        reimbursement.user_id == user.id
        and (payload.status != "withdrawn" or _is_decided(reimbursement))
        and not user.is_superuser
    ):
        # Someone else decides a processor's own request; they may only
        # withdraw it while it is pending.
        return 403, {"detail": "You cannot decide your own request"}
    return None


def patch_srp_request(request, request_id: int, payload: UpdateSrpRequest):
    if not EveFleetShipReimbursement.objects.filter(id=request_id).exists():
        return 404, {"detail": "Reimbursement does not exist"}

    # The row is locked from the status check to the save, so a withdrawal
    # and a decision on the same request cannot both succeed.
    with transaction.atomic():
        reimbursement = (
            EveFleetShipReimbursement.objects.select_for_update()
            .filter(id=request_id)
            .first()
        )
        if not reimbursement:
            return 404, {"detail": "Reimbursement does not exist"}

        if not can_update(request.user, reimbursement):
            return 403, {
                "detail": "User missing permission srp.change_evefleetshipreimbursement"
            }

        denied = require_current_srp_onboarding(request)
        if denied:
            return denied

        denied = _decision_denied(request.user, reimbursement, payload)
        if denied:
            return denied

        reason = (payload.reason or "").strip()
        if payload.status == "rejected" and not reason:
            return 400, {"detail": "Enter a reason to reject this request."}

        old_status = reimbursement.status
        reimbursement.status = payload.status
        if payload.status == "approved" and old_status != "approved":
            reimbursement.approved_at = timezone.now()
        reimbursement.save()

    if reimbursement.status in ["approved", "rejected"]:
        try:
            send_decision_notification(
                reimbursement,
                reason=reason if reimbursement.status == "rejected" else "",
            )
            mail_result = "Success"
        except DecisionMailFailed as err:
            # The decision is saved; only the mail failed, and ESI said why.
            logger.error(
                "SRP decision mail failed for reimbursement %s: %s",
                reimbursement.pk,
                err,
            )
            mail_result = f"Error sending mail: {err}"
        except Exception as err:  # pylint: disable=broad-exception-caught
            logger.exception(
                "SRP decision mail failed for reimbursement %s",
                reimbursement.pk,
            )
            mail_result = f"Error sending mail: {err}"
    else:
        mail_result = "N/A"

    return SrpPatchResult(
        database_update_status="Success",
        evemail_status=mail_result,
    )

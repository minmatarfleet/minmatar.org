"""PATCH /{int:request_id}/paid - record that an SRP request was paid."""

import logging

from django.db import transaction
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from onboarding.srp_gate import require_current_srp_onboarding
from srp.endpoints.requests.helpers import (
    OWN_REQUEST_DETAIL,
    already,
    reimbursement_to_response,
)
from srp.endpoints.requests.schemas import SrpPaidRequest, SrpRequestResponse
from srp.models import EveFleetShipReimbursement

logger = logging.getLogger(__name__)

PAYABLE_STATUSES = ("pending", "approved")

PATH = "/{int:request_id}/paid"
METHOD = "patch"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: SrpRequestResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "description": (
        "Record that the ISK for an SRP request was sent in game, or take "
        "that back. SRP processors only (srp.process), never on their own "
        "request. A request someone already paid answers 400 with their name."
    ),
}


def patch_srp_request_paid(request, request_id: int, payload: SrpPaidRequest):
    denied = require_feature(
        request.user, "srp.process"
    ) or require_current_srp_onboarding(request)
    if denied:
        return denied

    # Locked, so two people marking it at once can't both be told they paid.
    with transaction.atomic():
        reimbursement = (
            EveFleetShipReimbursement.objects.select_for_update()
            .filter(id=request_id)
            .first()
        )
        if not reimbursement:
            return 404, {"detail": "Reimbursement does not exist"}
        if (
            reimbursement.user_id == request.user.id
            and not request.user.is_superuser
        ):
            return 403, {"detail": OWN_REQUEST_DETAIL}
        if payload.paid:
            if reimbursement.paid_at:
                return 400, {"detail": already("paid", reimbursement.paid_by)}
            if reimbursement.status not in PAYABLE_STATUSES:
                return 400, {
                    "detail": f"This request is {reimbursement.status}"
                }
        reimbursement.paid_by = request.user if payload.paid else None
        reimbursement.paid_at = timezone.now() if payload.paid else None
        reimbursement.save(update_fields=["paid_by", "paid_at", "updated_at"])

    logger.info(
        "SRP request %s marked %s by user %s",
        reimbursement.pk,
        "paid" if payload.paid else "not paid",
        request.user.pk,
    )
    return SrpRequestResponse.model_validate(
        reimbursement_to_response(reimbursement, request.user)
    )

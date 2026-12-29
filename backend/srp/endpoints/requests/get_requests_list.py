"""GET \"\" — list SRP requests (filtered, paginated)."""

from groups.helpers.feature_access import require_feature
from ninja import Query

from app.errors import ErrorResponse
from app.paging import MAX_OFFSET
from authentication import AuthBearer
from onboarding.srp_gate import require_current_srp_onboarding
from srp.endpoints.requests.helpers import (
    can_review_fleet_requests,
    reimbursement_to_response,
    viewer_context,
    visible_reimbursements_qs,
)
from srp.endpoints.requests.schemas import (
    SrpRequestListSchema,
    SrpRequestResponse,
)

PATH = ""
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: SrpRequestListSchema, 403: ErrorResponse},
    "description": "List SRP requests visible to the caller with optional filters.",
}

DEFAULT_LIMIT = 50
MAX_LIMIT = 100


def list_srp_requests(
    request,
    fleet_id: int | None = None,
    status: str | None = None,
    user_id: int | None = None,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
):
    denied = require_feature(request.user, "srp.view")
    if denied:
        return denied

    denied = require_current_srp_onboarding(request)
    if denied:
        return denied

    qs = visible_reimbursements_qs(
        request.user,
        fleet_id=fleet_id,
        status=status,
        user_id=user_id,
    ).order_by("-id")

    total = qs.count()
    page = list(qs[offset : offset + limit])
    context = viewer_context(request.user, page)
    items = [
        SrpRequestResponse.model_validate(
            reimbursement_to_response(r, request.user, context)
        )
        for r in page
    ]

    return SrpRequestListSchema(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        can_review_fleet=can_review_fleet_requests(request.user, fleet_id),
    )

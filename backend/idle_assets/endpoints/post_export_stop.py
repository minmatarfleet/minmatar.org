from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.helpers.access import denied
from idle_assets.helpers.exports import NotFound, is_hauler, stop_offer

router = Router(tags=["Idle assets"])


@router.post(
    "/exports/{offer_id}/stop",
    response={204: None, 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
    summary="Stop buying: nobody else can say yes",
)
def post_export_stop(request, offer_id: int):
    refused = denied(request.user)
    if refused:
        return refused
    if not is_hauler(request.user):
        return 404, NOT_FOUND
    try:
        stop_offer(request.user, offer_id)
    except NotFound:
        return 404, NOT_FOUND
    return 204, None

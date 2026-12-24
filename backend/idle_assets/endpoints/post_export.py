from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.schemas import (
    ExportOfferCreated,
    ExportOfferRequest,
)
from idle_assets.helpers.access import denied
from idle_assets.helpers.exports import (
    NotFound,
    Refused,
    is_hauler,
    make_offer,
)

PATH = "/exports"
ROUTE_SPEC = {
    "response": {
        200: ExportOfferCreated,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Offer to buy the ships nobody flies at a station",
}


def post_export(request, payload: ExportOfferRequest):
    refused = denied(request.user)
    if refused:
        return refused
    if not is_hauler(request.user):
        return 404, NOT_FOUND
    try:
        offer = make_offer(
            request.user, payload.location_id, payload.percent, payload.budget
        )
    except NotFound:
        return 404, NOT_FOUND
    except Refused as why:
        return 400, ErrorResponse(detail=str(why))
    return ExportOfferCreated(offer_id=offer.pk)

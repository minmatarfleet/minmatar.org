from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND, sale_row
from idle_assets.endpoints.schemas import (
    AssetSaleContract,
    ExportAcceptRequest,
)
from idle_assets.helpers.access import denied
from idle_assets.helpers.exports import NotFound, Refused, accept
from idle_assets.helpers.places import places

router = Router(tags=["Idle assets"])


@router.post(
    "/offers/{offer_id}/accept",
    response={
        200: list[AssetSaleContract],
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Sell the ticked ships to a freighter pilot",
)
def post_offer_accept(request, offer_id: int, payload: ExportAcceptRequest):
    refused = denied(request.user)
    if refused:
        return refused
    try:
        sales = accept(request.user, offer_id, set(payload.type_ids))
    except NotFound:
        return 404, NOT_FOUND
    except Refused as why:
        return 400, ErrorResponse(detail=str(why))
    found = places(sale[0].invite.offer.location_id for sale in sales)
    return [
        sale_row(sale, found[sale[0].invite.offer.location_id].full_name or "")
        for sale in sales
    ]

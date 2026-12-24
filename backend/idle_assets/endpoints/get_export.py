from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.export_rows import detail
from idle_assets.endpoints.schemas import ExportOfferResponse
from idle_assets.helpers.access import denied
from idle_assets.helpers.exports import (
    NotFound,
    is_hauler,
    offer_of,
    offer_sales,
)
from idle_assets.helpers.places import places
from idle_assets.helpers.scopes import record
from idle_assets.models import AssetsRecord

router = Router(tags=["Idle assets"])


@router.get(
    "/exports/{offer_id}",
    response={
        200: ExportOfferResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="A hauler's own offer, and who said yes to it",
)
def get_export(request, offer_id: int):
    refused = denied(request.user)
    if refused:
        return refused
    if not is_hauler(request.user):
        return 404, NOT_FOUND
    try:
        offer = offer_of(request.user, offer_id)
    except NotFound:
        return 404, NOT_FOUND
    sales = offer_sales([offer]).get(offer.pk, [])
    if sales:
        record(
            request.user,
            AssetsRecord.Action.OPENED,
            f"Pilots selling to them (offer {offer.pk})",
        )
    return detail(
        offer,
        places({offer.location_id})[offer.location_id],
        offer.invites.count(),
        sales,
    )

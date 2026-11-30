"""GET /quote - price a haul: core route, else freeform."""

from ninja import Router

from authentication import AuthLenient
from freight.endpoints.freeform_common import quote_schema
from freight.endpoints.schemas import (
    FreightQuoteErrorResponse,
    FreightQuoteResponse,
)
from freight.helpers.freeform import FreightQuoteError, quote

router = Router(tags=["Freight"])


@router.get(
    "/quote",
    auth=AuthLenient(),
    response={200: FreightQuoteResponse, 400: FreightQuoteErrorResponse},
    summary="Price a haul between two stations or structures",
)
def get_freight_quote(
    request,
    origin_location_id: int,
    destination_location_id: int,
    m3: int,
    collateral: int = 0,
):
    try:
        result = quote(
            origin_location_id,
            destination_location_id,
            m3,
            collateral,
            request.auth,
        )
    except FreightQuoteError as error:
        return 400, FreightQuoteErrorResponse(
            code=error.code, detail=error.message
        )
    return 200, quote_schema(result)

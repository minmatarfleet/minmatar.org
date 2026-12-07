"""POST /discount-quotes - log a quote a pilot took with a discount code.

The website calls it when the pilot opens the contract instructions, not on
every recalculation. The haul is priced again here: nothing the client says
about the price is stored.
"""

from datetime import timedelta

from django.utils import timezone
from ninja import Router
from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from authentication import AuthLenient
from freight.helpers.discount_rate_limit import may_log_quote
from freight.helpers.freeform import (
    FreightQuoteError,
    quote,
    resolve_options,
)
from freight.models import FreightDiscountQuote

router = Router(tags=["Freight"])

# Opening the instructions again for the same haul is the same quote.
SAME_QUOTE_WITHIN = timedelta(hours=1)
# A signed-out visitor can post this, so one code logs at most this many an
# hour: far above real use, and it bounds the table.
MAX_PER_CODE_PER_HOUR = 200


class DiscountQuoteRequest(BaseModel):
    origin_location_id: int = Field(ge=0, le=2**62)
    destination_location_id: int = Field(ge=0, le=2**62)
    m3: int = Field(ge=0, le=10**9)
    collateral: int = Field(default=0, ge=0, le=10**15)
    corporation_id: int | None = None
    express: bool = False
    urgent: bool = False
    discount_code: str = Field(max_length=64)


@router.post(
    "/discount-quotes",
    auth=AuthLenient(),
    response={204: None, 429: ErrorResponse},
    summary="Log a quote taken with a discount code",
)
def post_freight_discount_quote(request, payload: DiscountQuoteRequest):
    if not may_log_quote(request):
        return 429, ErrorResponse.new("Too many quotes, try again shortly")
    try:
        result = quote(
            payload.origin_location_id,
            payload.destination_location_id,
            payload.m3,
            payload.collateral,
            request.auth,
            resolve_options(
                request.auth,
                corporation_id=payload.corporation_id,
                express=payload.express,
                urgent=payload.urgent,
                discount_code=payload.discount_code,
            ),
        )
    except FreightQuoteError:
        return 204, None
    discount = result.discount
    if discount is None or discount.error:
        return 204, None
    fields = {
        "code": discount.row,
        "user": request.auth if request.auth.is_authenticated else None,
        "origin_location_id": result.origin.location_id,
        "destination_location_id": result.destination.location_id,
        "m3": result.m3,
        "collateral": result.collateral,
    }
    since = timezone.now() - SAME_QUOTE_WITHIN
    recent = FreightDiscountQuote.objects.filter(
        code=discount.row, created_at__gte=since
    )
    if (
        not recent.filter(**fields).exists()
        and recent.count() < MAX_PER_CODE_PER_HOUR
    ):
        FreightDiscountQuote.objects.create(
            reward=result.reward, discount=discount.amount, **fields
        )
    return 204, None

"""GET /quote-options - what this pilot can pick beside the haul."""

from ninja import Router

from authentication import AuthLenient
from freight.endpoints.schemas import (
    FreightQuoteCorporation,
    FreightQuoteOptionsResponse,
)
from freight.helpers.freeform import can_mark_urgent, service_corporations_for
from freight.helpers.pricing import millions_to_isk
from freight.models import FreightPricingSettings, FreightSettings

router = Router(tags=["Freight"])


@router.get(
    "/quote-options",
    auth=AuthLenient(),
    response=FreightQuoteOptionsResponse,
    summary="Alliance logistics, Express and Urgent for this pilot",
)
def get_freight_quote_options(request):
    settings = FreightPricingSettings.load()
    service = FreightSettings.objects.order_by("pk").first()
    return FreightQuoteOptionsResponse(
        corporations=[
            FreightQuoteCorporation(
                corporation_id=row.corporation_id,
                name=row.name,
                ticker=row.ticker,
            )
            for row in service_corporations_for(request.auth)
        ],
        can_mark_urgent=can_mark_urgent(request.auth),
        express_fee=millions_to_isk(settings.express_fee_millions),
        express_expiration_days=settings.express_expiration_days,
        express_days_to_complete=settings.express_days_to_complete,
        quote_disclaimer=service.quote_disclaimer if service else "",
    )

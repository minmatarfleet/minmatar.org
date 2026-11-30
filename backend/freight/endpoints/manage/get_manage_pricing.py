"""GET /manage/pricing - the freeform pricing settings."""

from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    PricingSettings,
    pricing_schema,
)
from freight.models import FreightPricingSettings

PATH = "/manage/pricing"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Freight pricing settings",
    "auth": AuthBearer(),
    "response": {200: PricingSettings, 403: ErrorResponse},
}


def get_manage_pricing(request):
    if not can_manage(request.user):
        return forbidden()
    return 200, pricing_schema(FreightPricingSettings.load())

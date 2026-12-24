"""GET /settings - what each LP corp's LP is bought and sold for."""

from typing import List

from authentication import AuthBearer
from app.errors import ErrorResponse
from industry.endpoints.loyalty.settings_common import (
    SettingsCurrency,
    can_edit_settings,
    currency_schema,
    forbidden,
)
from industry.models import IndustryLoyaltyPoint

PATH = "/settings"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "LP prices, volume discounts and what is open",
    "auth": AuthBearer(),
    "response": {200: List[SettingsCurrency], 403: ErrorResponse},
}


def get_settings(request):
    if not can_edit_settings(request.user):
        return forbidden()
    currencies = IndustryLoyaltyPoint.objects.prefetch_related(
        "volume_discounts"
    ).order_by("name")
    return 200, [currency_schema(c) for c in currencies]

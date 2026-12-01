"""GET /manage/service-corporations - corporations hauled at cost."""

from typing import List

from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    ServiceCorporation,
    service_corporation_schema,
)
from freight.models import FreightServiceCorporation

PATH = "/manage/service-corporations"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Corporations that get corporation service",
    "auth": AuthBearer(),
    "response": {200: List[ServiceCorporation], 403: ErrorResponse},
}


def get_manage_service_corporations(request):
    if not can_manage(request.user):
        return forbidden()
    return 200, [
        service_corporation_schema(row)
        for row in FreightServiceCorporation.objects.all()
    ]

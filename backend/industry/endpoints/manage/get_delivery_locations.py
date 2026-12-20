"""GET /delivery-locations - every delivery location, active or not."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.manage.schemas import ManageLocationResponse
from industry.helpers.order_manage import (
    is_order_manager,
    location_row,
    manageable_locations,
)

PATH = "/delivery-locations"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Delivery locations for order managers, inactive ones too",
    "auth": AuthBearer(),
    "response": {200: List[ManageLocationResponse], 403: ErrorResponse},
}


def get_delivery_locations(request):
    if not is_order_manager(request.user):
        return 403, ErrorResponse(detail="Order managers only.")
    return [location_row(loc) for loc in manageable_locations(request.user)]

"""GET /delivery-location-candidates - locations that could deliver."""

from typing import List

from django.db.models import Q

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.manage.schemas import ManageLocationResponse
from industry.helpers.order_manage import (
    is_order_manager,
    locations_visible_to,
)

PATH = "/delivery-location-candidates"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Known locations not yet taking industry deliveries",
    "auth": AuthBearer(),
    "response": {200: List[ManageLocationResponse], 403: ErrorResponse},
}


def get_location_candidates(request, q: str = ""):
    if not is_order_manager(request.user):
        return 403, ErrorResponse(detail="Order managers only.")
    query = q.strip()[:64]
    locations = locations_visible_to(request.user).filter(
        industry_delivery=False, staging_active=False
    )
    if query:
        locations = locations.filter(
            Q(location_name__icontains=query)
            | Q(short_name__icontains=query)
            | Q(solar_system_name__icontains=query)
        )
    return [
        ManageLocationResponse(
            location_id=loc.location_id,
            location_name=loc.location_name,
            short_name=loc.short_name or loc.location_name,
            solar_system_name=loc.solar_system_name,
            staging=False,
            active=False,
            order_count=0,
        )
        for loc in locations.order_by("short_name")[:25]
    ]

"""add_hub"""

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveLocation
from manage_hub.changes import added, saving
from market.endpoints.hubs.common import (
    allowed,
    forbidden,
    hub_response,
)
from market.endpoints.hubs.schemas import (
    HubResponse,
    HubCreateRequest,
)

PATH = "/hubs"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Add a market hub (or switch an existing location on)",
    "auth": AuthBearer(),
    "response": {
        200: HubResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
}


def add_hub(request, payload: HubCreateRequest):
    if not allowed(request):
        return forbidden()
    location = EveLocation.objects.filter(
        location_id=payload.location_id
    ).first()
    is_new = location is None
    if is_new:
        if not (
            payload.location_name
            and payload.solar_system_id
            and payload.solar_system_name
        ):
            return 400, ErrorResponse.new(
                "A new location needs a name, solar system id and name"
            )
        location = EveLocation(
            location_id=payload.location_id,
            location_name=payload.location_name,
            short_name=payload.short_name or payload.location_name[:32],
            solar_system_id=payload.solar_system_id,
            solar_system_name=payload.solar_system_name,
            region_id=payload.region_id,
            is_structure=payload.is_structure,
        )
    location.market_active = True
    location.prices_active = True
    summary = (
        f"Market hub added: {location.location_name} "
        f"({location.location_id})"
    )
    if is_new:
        with transaction.atomic():
            location.save()
            added(request.user, location, summary, kind="hub")
    else:
        with saving(request.user, location, summary, kind="hub"):
            location.save()
    return 200, hub_response(location)

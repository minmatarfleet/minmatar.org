"""PATCH /delivery-locations/{id} - rename, deactivate or reactivate."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveLocation
from industry.endpoints.manage.schemas import (
    ManageLocationPatch,
    ManageLocationResponse,
)
from industry.helpers.order_manage import (
    apply_location_change,
    clean_short_name,
    is_order_manager,
    location_row,
    manageable_locations,
)

PATH = "/delivery-locations/{int:location_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": (
        "Edit a delivery location. Deactivating never deletes it, so "
        "orders that use it keep it."
    ),
    "auth": AuthBearer(),
    "response": {
        200: ManageLocationResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def patch_delivery_location(
    request, location_id: int, payload: ManageLocationPatch
):
    if not is_order_manager(request.user):
        return 403, ErrorResponse(detail="Order managers only.")
    if not manageable_locations(request.user).filter(pk=location_id).exists():
        return 404, ErrorResponse(detail=f"Location {location_id} not found.")
    location = EveLocation.objects.get(pk=location_id)
    short_name = None
    if payload.short_name is not None:
        short_name = clean_short_name(payload.short_name)
        if short_name is None:
            return 400, ErrorResponse(
                detail="Short name must be 1 to 32 characters."
            )
    error = apply_location_change(
        request.user, location, short_name=short_name, active=payload.active
    )
    if error:
        return 400, ErrorResponse(detail=error)
    return location_row(location)

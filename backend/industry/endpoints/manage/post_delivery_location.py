"""POST /delivery-locations - turn industry delivery on for a location."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.manage.schemas import (
    ManageLocationAdd,
    ManageLocationResponse,
)
from industry.helpers.order_manage import (
    clean_short_name,
    is_order_manager,
    location_row,
    locations_visible_to,
    record,
)
from industry.models import IndustryManageAudit
from manage_hub.changes import saving

PATH = "/delivery-locations"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Add a known location as an industry delivery location",
    "auth": AuthBearer(),
    "response": {
        200: ManageLocationResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_delivery_location(request, payload: ManageLocationAdd):
    if not is_order_manager(request.user):
        return 403, ErrorResponse(detail="Order managers only.")
    location = (
        locations_visible_to(request.user)
        .filter(pk=payload.location_id)
        .first()
    )
    if location is None:
        return 404, ErrorResponse(
            detail=f"Location {payload.location_id} not found."
        )
    if location.industry_delivery or location.staging_active:
        return 400, ErrorResponse(
            detail="That location already takes industry deliveries."
        )
    short_name = None
    if payload.short_name is not None:
        short_name = clean_short_name(payload.short_name)
        if short_name is None:
            return 400, ErrorResponse(
                detail="Short name must be 1 to 32 characters."
            )
    changes = {"industry_delivery": [False, True]}
    if short_name is not None and short_name != location.short_name:
        changes["short_name"] = [location.short_name, short_name]
        location.short_name = short_name
    with saving(request.user, location, kind="delivery"):
        location.industry_delivery = True
        location.save(update_fields=["industry_delivery", "short_name"])
        record(
            request.user,
            IndustryManageAudit.Action.LOCATION_ADDED,
            location.location_id,
            changes,
        )
    return location_row(location)

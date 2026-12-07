"""GET /facilities/{facility_key} - facility detail with live ESI cost indices."""

from app.errors import ErrorResponse
from industry.endpoints.planner.schemas import FacilityDetailSchema
from industry.helpers.facility_api import facility_detail
from industry.helpers.facility_profiles import facility_exists

PATH = "facilities/{facility_key}"
METHOD = "get"
ROUTE_SPEC = {
    "summary": (
        "Facility profile detail: structures, job-class bonuses, "
        "and live ESI cost indices for the facility system"
    ),
    "response": {
        200: FacilityDetailSchema,
        404: ErrorResponse,
        502: ErrorResponse,
    },
}


def get_facility(request, facility_key: str):
    key = facility_key.lower().strip()
    if not facility_exists(key):
        return 404, ErrorResponse(detail=f"Unknown facility {facility_key!r}")
    try:
        return facility_detail(key)
    except ValueError as exc:
        return 502, ErrorResponse(detail=str(exc))

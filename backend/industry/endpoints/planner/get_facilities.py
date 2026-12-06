"""GET /facilities - list planner facilities from reported structures."""

from typing import List

from industry.endpoints.planner.schemas import FacilitySummarySchema
from industry.helpers.facility_api import list_facility_summaries

PATH = "facilities"
METHOD = "get"
ROUTE_SPEC = {
    "summary": (
        "List planner facilities: systems with a reported industry "
        "structure, costed with their scanned fittings"
    ),
    "response": {
        200: List[FacilitySummarySchema],
    },
}


def get_facilities(request):
    return list_facility_summaries()

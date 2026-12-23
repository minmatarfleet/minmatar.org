"""POST /build-list - read a pasted list of things to build."""

from app.throttles import CallerRateThrottle
from industry.endpoints.planner.schemas import (
    BuildListRequestSchema,
    BuildListSchema,
)
from industry.helpers.build_batch import read_build_list

PATH = "build-list"
METHOD = "post"
ROUTE_SPEC = {
    "throttle": [CallerRateThrottle("30/m", scope="build-list")],
    "summary": (
        "The items of an EVE paste that can be built, ten at most, and the "
        "names left out. Saves nothing"
    ),
    "response": {200: BuildListSchema},
}


def post_build_list(request, payload: BuildListRequestSchema):
    return 200, read_build_list(payload.paste)

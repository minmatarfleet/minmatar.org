"""POST /improvements - how the batch the planner shows could earn more."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthLenient
from industry.endpoints.planner.batch_helpers import read_batch
from industry.endpoints.planner.post_profit import NEW_ITEMS
from industry.endpoints.planner.schemas import (
    BuildImprovementsSchema,
    BuildProfitRequestSchema,
)
from industry.helpers.build_batch import (
    better_sizes,
    build_batch,
    help_worth_asking,
    uncached_items,
)
from industry.helpers.refiners import helper_refiners

PATH = "improvements"
METHOD = "post"
ROUTE_SPEC = {
    # Up to a dozen plans at one location.
    "throttle": [CallerRateThrottle("30/m", scope="build-improvements")],
    "auth": AuthLenient(),
    "summary": (
        "For the request of POST /profit: a batch size that wastes less, "
        "with sizes to compare (one item only), and what a member with "
        "better refining skills would add. Saves nothing"
    ),
    "response": {
        200: BuildImprovementsSchema,
        400: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_improvements(request, payload: BuildProfitRequestSchema):
    user = request.auth
    try:
        wanted = read_batch(user, payload)
        NEW_ITEMS.spend(request, uncached_items(wanted.batch))
        result = build_batch(wanted.batch)
    except LookupError as exc:
        return 404, ErrorResponse(detail=str(exc))
    except ValueError as exc:
        return 400, ErrorResponse(detail=str(exc))
    here = next(
        (
            row
            for row in result["locations"]
            if row["key"] == result["location"]
        ),
        None,
    )
    if here is None:
        return 200, {"sizes": [], "suggested": None}
    # Counted with the best skills, there is nobody better to ask.
    helper = (
        next(iter(helper_refiners(user)), None)
        if here["refine_rate"] and wanted.picked is not None
        else None
    )
    return 200, {
        **better_sizes(wanted.batch, here["key"]),
        "help_isk": (
            help_worth_asking(wanted.batch, here, helper.refiner)
            if helper is not None
            else None
        ),
    }

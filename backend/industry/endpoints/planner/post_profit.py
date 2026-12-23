"""POST /profit - what building one or several items earns at each location."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthLenient
from groups.helpers.feature_access import is_community_member
from industry.endpoints.planner.batch_helpers import (
    PlannerRequest,
    read_batch,
)
from industry.endpoints.planner.schemas import (
    BuildProfitRequestSchema,
    BuildProfitSchema,
)
from industry.helpers.build_batch import (
    build_batch,
    uncached_items,
    with_refiners,
)
from industry.helpers.refiners import RefiningCharacter, helper_refiners
from industry.helpers.reprocessing_skills import (
    SKILL_REPROCESSING,
    SKILL_REPROCESSING_EFFICIENCY,
    SKILL_SIMPLE_ORE_PROCESSING,
    SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
)

PATH = "profit"
METHOD = "post"
# A request can hold ten items, and each new one costs a few dozen plans.
NEW_ITEMS = CallerRateThrottle("60/m", scope="build-profit-items")
ROUTE_SPEC = {
    "throttle": [CallerRateThrottle("30/m", scope="build-profit")],
    "auth": AuthLenient(),
    "summary": (
        "Profit of building up to ten items at every planner facility that "
        "makes them all, best first, with what to build or buy at the picked "
        "one. Signed in, the ore counts with the skills of the caller's best "
        "refiner; anyone else gets the best skills. Saves nothing. Omit a "
        "quantity for a usual batch"
    ),
    "response": {
        200: BuildProfitSchema,
        400: ErrorResponse,
        404: ErrorResponse,
    },
}


def _refiners(user, wanted: PlannerRequest, location: str) -> dict:
    helpers = helper_refiners(user)
    earned = with_refiners(
        wanted.batch,
        location,
        [row.refiner for row in (*wanted.own, *helpers)],
    )

    def summary(row: RefiningCharacter) -> dict:
        here = earned[row.refiner]
        return {
            "character_id": row.character.character_id,
            "character_name": row.character.character_name,
            "refine_rate": here["refine_rate"],
            "profit_isk": here["profit_isk"],
            "margin_percent": here["margin_percent"],
        }

    return {
        "characters": [
            {
                **summary(row),
                "reprocessing_level": row.levels[SKILL_REPROCESSING],
                "reprocessing_efficiency_level": row.levels[
                    SKILL_REPROCESSING_EFFICIENCY
                ],
                "simple_ore_processing_level": row.levels[
                    SKILL_SIMPLE_ORE_PROCESSING
                ],
                "ubiquitous_moon_ore_processing_level": row.levels[
                    SKILL_UBIQUITOUS_MOON_ORE_PROCESSING
                ],
                "implant_bonus": row.implant,
                "helps_others": row.helps_others,
            }
            for row in wanted.own
        ],
        "helpers": [
            {**summary(row), "ore": earned[row.refiner]["ore"]}
            for row in helpers
        ],
        "can_ask": is_community_member(user),
    }


def post_profit(request, payload: BuildProfitRequestSchema):
    user = request.auth
    try:
        wanted = read_batch(user, payload)
        NEW_ITEMS.spend(request, uncached_items(wanted.batch))
        result = build_batch(wanted.batch)
    except LookupError as exc:
        return 404, ErrorResponse(detail=str(exc))
    except ValueError as exc:
        return 400, ErrorResponse(detail=str(exc))
    for row in result["inventions"]:
        own = wanted.blueprints.get(row["type_id"])
        row["own_copies"] = own and {"me": own.me, "te": own.te}
    here = next(
        (
            row
            for row in result["locations"]
            if row["key"] == result["location"]
        ),
        None,
    )
    if here is None or not here["refine_rate"]:
        return 200, result
    picked = wanted.picked
    if picked is not None:
        is_own = picked.character.user_id == user.pk
        result["refiner"] = {
            "character_id": picked.character.character_id,
            "character_name": picked.character.character_name,
            "is_own": is_own,
            "implant_bonus": picked.implant if is_own else 0,
        }
    if payload.with_refiners:
        result["refiners"] = _refiners(user, wanted, here["key"])
    return 200, result

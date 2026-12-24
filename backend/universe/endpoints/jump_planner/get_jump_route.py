"""GET /jump-planner/route - one ship's jumps, planned."""

from ninja import Query, Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from universe.endpoints.jump_planner.planned import (
    JumpNotFound,
    JumpRouteQuery,
    plan_jump,
)
from universe.endpoints.jump_planner.schemas import JumpRouteResponse
from universe.jump.starmap import StarMapMissing
from universe.router import STRUCTURES_FEATURE

router = Router(tags=["Universe"])


@router.get(
    "/route",
    summary="Plan one capital ship's jumps",
    auth=AuthBearer(),
    response={
        200: JumpRouteResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        503: ErrorResponse,
    },
)
def get_jump_route(request, query: Query[JumpRouteQuery]):
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot use the jump planner")
    try:
        return plan_jump(request.user, query)
    except StarMapMissing as error:
        return 503, ErrorResponse.log("The star map is missing", error)
    except JumpNotFound as error:
        return 404, ErrorResponse(detail=str(error))

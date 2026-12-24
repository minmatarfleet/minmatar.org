"""POST /jump-planner/undock-watches - say when a stuck capital can leave."""

from ninja import Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from universe.jump.starmap import StarMapMissing, star_map
from universe.jump.undock import is_stuck
from universe.models import UndockWatch
from universe.router import STRUCTURES_FEATURE

router = Router(tags=["Universe"])


class UndockWatchRequest(Schema):
    ship_type_id: int
    character_id: int
    system_id: int


@router.post(
    "/undock-watches",
    summary="Tell me when this capital can undock",
    auth=AuthBearer(),
    response={
        204: None,
        403: ErrorResponse,
        404: ErrorResponse,
        503: ErrorResponse,
    },
)
def post_undock_watch(request, payload: UndockWatchRequest):
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot use the jump planner")
    try:
        universe = star_map()
    except StarMapMissing as error:
        return 503, ErrorResponse.log("The star map is missing", error)
    if not is_stuck(request.user, **payload.dict()):
        return 404, ErrorResponse(detail="That ship isn't stuck there")
    UndockWatch.objects.get_or_create(
        user=request.user,
        **payload.dict(),
        defaults={
            "ship_name": universe.ships[payload.ship_type_id].name,
            "system_name": universe.systems[payload.system_id].name,
        },
    )
    return 204, None

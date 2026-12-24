"""POST /jump-planner/asks - ask pilots for the cynos of a planned move."""

from datetime import timedelta
from typing import List

from django.utils import timezone
from ninja import Field, Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters import user_primary_character
from groups.helpers.feature_access import can_use_feature
from universe.endpoints.jump_planner.planned import (
    ASK_FEATURE,
    JumpNotFound,
    JumpRouteQuery,
    plan_jump,
)
from universe.endpoints.jump_planner.schemas import JumpAsk
from universe.jump.asks import AskRefused, Wanted, ask
from universe.jump.cynos import willing
from universe.jump.starmap import StarMapMissing, star_map
from universe.router import STRUCTURES_FEATURE

router = Router(tags=["Universe"])

# Reading the page takes a moment: the time may just have passed.
LATE = timedelta(minutes=5)


class CynoAskRequest(JumpRouteQuery):
    # The stops to ask for, out of the route's.
    system_ids: List[int] = Field(min_length=1, max_length=31)
    # The page's address, for the link in the answers.
    query: str = Field(default="", max_length=500, pattern=r"^[\w=&%,:.+-]*$")


@router.post(
    "/asks",
    summary="Ask for the cynos of a planned jump",
    auth=AuthBearer(),
    response={
        200: JumpAsk,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        503: ErrorResponse,
    },
)
def post_cyno_ask(request, payload: CynoAskRequest):
    user = request.user
    if not can_use_feature(user, STRUCTURES_FEATURE) or not can_use_feature(
        user, ASK_FEATURE
    ):
        return 403, ErrorResponse(detail="You cannot ask for cynos")
    try:
        route = plan_jump(user, payload)
        universe = star_map()
    except StarMapMissing as error:
        return 503, ErrorResponse.log("The star map is missing", error)
    except JumpNotFound as error:
        return 404, ErrorResponse(detail=str(error))
    plan = next((p for p in route.plans if p.key == route.plan), None)
    if plan is None:
        return 400, ErrorResponse(detail="There is no route to ask for")
    if route.leaving < timezone.now() - LATE:
        return 400, ErrorResponse(detail="That time has passed. Pick another")
    pilots = willing(user, universe.ships[route.ship.type_id], universe)
    wanted = [
        Wanted(
            system_id=stop.system_id,
            system_name=stop.system_name,
            at=timing.arrive,
            pilots=pilots.get(stop.system_id, []),
        )
        for stop, timing in zip(route.stops, plan.timings)
        if stop.system_id in payload.system_ids and pilots.get(stop.system_id)
    ]
    try:
        made = ask(
            user,
            wanted,
            character_id=payload.character_id,
            pilot_name=_asker(user, payload.character_id),
            ship_type_id=route.ship.type_id,
            ship_name=route.ship.type_name,
            query=payload.query,
        )
    except AskRefused as error:
        return 400, ErrorResponse(detail=str(error))
    return JumpAsk(id=made.pk, query=made.query)


def _asker(user, character_id) -> str:
    own = user.evecharacter_set.filter(character_id=character_id).first()
    character = own or user_primary_character(user)
    return character.character_name if character else user.username

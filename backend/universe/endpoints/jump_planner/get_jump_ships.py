"""GET /jump-planner/ships - the capitals a pilot can plan a jump for."""

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from universe.endpoints.jump_planner.schemas import (
    JumpOwnedShip,
    JumpShip,
    JumpShipsResponse,
    JumpSystem,
)
from universe.jump.pilot import owned_ships
from universe.jump.starmap import StarMapMissing, star_map
from universe.jump.warzone import closed_to_us, holders
from universe.router import STRUCTURES_FEATURE

router = Router(tags=["Universe"])


@router.get(
    "/ships",
    summary="Your capitals, and the ones to try on",
    auth=AuthBearer(),
    response={
        200: JumpShipsResponse,
        403: ErrorResponse,
        503: ErrorResponse,
    },
)
def get_jump_ships(request):
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot use the jump planner")
    try:
        universe = star_map()
    except StarMapMissing as error:
        return 503, ErrorResponse.log("The star map is missing", error)
    closed = closed_to_us(holders(), universe.gates)
    owned = []
    for row in owned_ships(request.user, universe):
        system = universe.systems.get(row.system_id)
        owned.append(
            JumpOwnedShip(
                type_id=row.ship.type_id,
                type_name=row.ship.name,
                character_id=row.character_id,
                character_name=row.character_name,
                system=(
                    JumpSystem(
                        system_id=system.system_id, system_name=system.name
                    )
                    if system
                    else None
                ),
                can_undock=not (row.in_station and row.system_id in closed),
            )
        )
    others = sorted(universe.ships.values(), key=lambda ship: ship.name)
    return JumpShipsResponse(
        owned=owned,
        others=[
            JumpShip(type_id=ship.type_id, type_name=ship.name)
            for ship in others
        ],
    )

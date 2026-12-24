"""GET /jump-planner/route - the stops, timers and docks of one move."""

from datetime import timedelta
from typing import Optional

from django.utils import timezone
from ninja import Query, Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.constants import AMARR_FACTION_ID, MINMATAR_FACTION_ID
from eveonline.models import EveCharacter
from groups.helpers.feature_access import can_use_feature
from universe.endpoints.jump_planner.schemas import (
    JumpFatigue,
    JumpKiller,
    JumpMapSystem,
    JumpOtherSystem,
    JumpPlan,
    JumpRouteResponse,
    JumpShip,
    JumpStation,
    JumpStop,
    JumpTiming,
)
from universe.jump.pilot import fatigue_now, jump_skills, owned_ships
from universe.jump.plan import Planner, RouteProblem, departure
from universe.jump.starmap import LY_IN_METRES, StarMapMissing, star_map
from universe.jump.timers import MAX_FATIGUE
from universe.router import STRUCTURES_FEATURE

router = Router(tags=["Universe"])

HOLDERS = {AMARR_FACTION_ID: "amarr", MINMATAR_FACTION_ID: "minmatar"}
MAX_STOPS = 30
# Light years shown around the route, so the map says where it is.
MAP_MARGIN = 5.0
# The page draws a box this much wider than high, and shows a little of what
# is outside it when there is room.
MAP_SHAPE = 1.25
MAP_BEYOND = (0.6, 0.85)


class JumpRouteQuery(Schema):
    ship_type_id: int
    # Whose ship and skills. Without one, level V is assumed.
    character_id: Optional[int] = None
    # Defaults to where that character's ship is.
    from_system_id: Optional[int] = None
    to_system_id: Optional[int] = None
    # EVE time, HH:MM: the next time the clock says so.
    leaving: Optional[str] = None
    # Minutes left now. Without it, read from ESI when we may.
    fatigue: Optional[int] = None
    # The stops the pilot picked, as system ids with commas.
    stops: str = ""
    plan: Optional[str] = None


def _position(system) -> dict:
    # EVE's map looks down on the galaxy with north, +z, at the top.
    return {
        "x": round(system.x / LY_IN_METRES, 2),
        "y": round(-system.z / LY_IN_METRES, 2),
    }


class _Drawer:
    """Star map rows as the page needs them."""

    def __init__(self, planner):
        self.planner = planner

    def held_by(self, system_id):
        return HOLDERS.get(self.planner.held.get(system_id))

    def point(self, system) -> dict:
        return {
            "system_id": system.system_id,
            "system_name": system.name,
            "held_by": self.held_by(system.system_id),
            "closed": system.system_id in self.planner.closed,
            **_position(system),
        }

    def around(self, points) -> list[JumpMapSystem]:
        """Every system in the box around these, wide enough for the map."""
        xs = [point["x"] for point in points]
        ys = [point["y"] for point in points]
        width = max(xs) - min(xs) + 2 * MAP_MARGIN
        height = max(ys) - min(ys) + 2 * MAP_MARGIN
        side = max(width, height * MAP_SHAPE)
        middle_x = (max(xs) + min(xs)) / 2
        middle_y = (max(ys) + min(ys)) / 2
        half_width = side * MAP_BEYOND[0]
        half_height = side / MAP_SHAPE * MAP_BEYOND[1]
        rows = []
        for system in self.planner.universe.systems.values():
            place = _position(system)
            if (
                abs(place["x"] - middle_x) <= half_width
                and abs(place["y"] - middle_y) <= half_height
            ):
                rows.append(
                    JumpMapSystem(
                        held_by=self.held_by(system.system_id), **place
                    )
                )
        return rows

    def stop(self, stop) -> JumpStop:
        return JumpStop(
            **self.point(stop.system),
            ly=round(stop.ly, 1),
            dock=stop.dock.status,
            dock_name=stop.dock.name,
            stations=[
                JumpStation(
                    name=place.name,
                    place=place.place,
                    lets_in=place.lets_in,
                    is_structure=place.is_structure,
                )
                for place in stop.dock.places
            ],
            capitals_lost=stop.losses.capitals,
            cyno_ships_lost=stop.losses.cyno_hours,
            killers=[
                JumpKiller(
                    entity_id=killer.entity_id,
                    kind=killer.kind,
                    name=killer.name,
                    capitals=killer.capitals,
                    force_recons=killer.force_recons,
                    black_ops=killer.black_ops,
                )
                for killer in stop.losses.killers
            ],
            killer_count=stop.losses.killer_count,
            others=[
                JumpOtherSystem(
                    **self.point(other.system),
                    ly_in=round(other.ly_in, 1),
                    ly_on=round(other.ly_on, 1),
                    red_seconds=round(other.red * 60),
                    dock=other.dock.status,
                    dock_name=other.dock.name,
                    capitals_lost=other.capitals_lost,
                )
                for other in stop.others
            ],
        )


def _plan(plan, stops, leaving) -> JumpPlan:
    def at(minutes):
        return leaving + timedelta(minutes=minutes)

    return JumpPlan(
        key=plan.key,
        rest_system_name=(
            stops[plan.rest_index].system.name
            if plan.rest_index is not None
            else ""
        ),
        leaves=at(plan.starts),
        takes_minutes=plan.takes,
        last_red_seconds=round(plan.last_red * 60),
        fatigue_minutes=round(plan.fatigue),
        timings=[
            JumpTiming(
                arrive=at(timing.arrive),
                red_seconds=round(timing.red * 60),
                jump=at(timing.jump) if timing.jump is not None else None,
                rests=timing.rests,
            )
            for timing in plan.stops
        ],
    )


def _fatigue(character, typed: int | None) -> JumpFatigue:
    if typed is not None:
        minutes = min(max(typed, 0), int(MAX_FATIGUE))
        return JumpFatigue(minutes=minutes, source="typed")
    minutes = fatigue_now(character) if character else None
    if minutes is None:
        return JumpFatigue(minutes=0, source="unknown")
    return JumpFatigue(minutes=minutes, source="eve")


def _picked(text: str) -> list[int]:
    parts = [part.strip() for part in text.split(",")]
    return [int(part) for part in parts if part.isdecimal()][:MAX_STOPS]


def _ships_of(user, character, ship, universe) -> list:
    """Where this pilot has a ship like this one."""
    if character is None:
        return []
    return [
        row
        for row in owned_ships(user, universe)
        if row.ship.type_id == ship.type_id
        and row.character_id == character.character_id
        and row.system_id
    ]


def _is_stuck(owned, origin_id, closed) -> bool:
    """Stations of an enemy-held system let nothing but a capsule out. A
    structure does, and a ship the pilot only tries on isn't in one."""
    here = [row for row in owned if row.system_id == origin_id]
    return (
        origin_id in closed
        and bool(here)
        and all(row.in_station for row in here)
    )


def _fill_route(answer, draw, ends, fatigue: float, query) -> list:
    """The stops and plans, or why there are none. Returns the systems on
    the way."""
    try:
        route = draw.planner.route(
            *ends, fatigue, _picked(query.stops), query.plan
        )
    except RouteProblem as problem:
        answer.problem = problem.code
        return []
    answer.stops = [draw.stop(stop) for stop in route.stops]
    answer.plans = [
        _plan(plan, route.stops, answer.leaving) for plan in route.plans
    ]
    answer.plan = route.chosen.key
    answer.total_ly = round(route.total_ly, 1)
    answer.fuel = route.fuel
    return [stop.system for stop in route.stops]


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
        universe = star_map()
    except StarMapMissing as error:
        return 503, ErrorResponse.log("The star map is missing", error)
    ship = universe.ships.get(query.ship_type_id)
    if ship is None:
        return 404, ErrorResponse(detail="Ship not found")
    character = None
    if query.character_id is not None:
        character = EveCharacter.objects.filter(
            character_id=query.character_id, user=request.user
        ).first()
        if character is None:
            return 404, ErrorResponse(detail="Character not found")
    owned = _ships_of(request.user, character, ship, universe)
    origin_id = query.from_system_id or (owned[0].system_id if owned else None)
    for system_id in (origin_id, query.to_system_id):
        if system_id is not None and system_id not in universe.systems:
            return 404, ErrorResponse(detail="System not found")
    origin = universe.systems.get(origin_id)
    destination = universe.systems.get(query.to_system_id)

    skills = jump_skills(character)
    planner = Planner(universe, request.user, character, ship, skills)
    draw = _Drawer(planner)
    now = timezone.now()
    leaving = departure(query.leaving, now)
    fatigue = _fatigue(character, query.fatigue)
    answer = JumpRouteResponse(
        ship=JumpShip(type_id=ship.type_id, type_name=ship.name),
        origin=draw.point(origin) if origin else None,
        destination=draw.point(destination) if destination else None,
        leaving=leaving,
        fatigue=fatigue,
        assumed_skills=skills.assumed,
        range_ly=round(planner.reach, 1),
        fuel_name=ship.fuel_name,
        needs_keepstar=ship.is_supercapital,
        stuck=_is_stuck(owned, origin_id, planner.closed),
    )
    ends = [system for system in (origin, destination) if system]
    if answer.stuck:
        ends = [origin]
    elif len(ends) == 2:
        # Fatigue runs out while the pilot waits to leave.
        waits = max(0.0, (leaving - now).total_seconds() / 60)
        left = max(0.0, fatigue.minutes - waits)
        ends += _fill_route(answer, draw, ends, left, query)
    if ends:
        answer.map = draw.around([draw.point(system) for system in ends])
    return answer

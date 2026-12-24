"""One route, worked out for the page: stops, timers, docks and dangers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.utils import timezone

from universe.jump import docking, losses, timers, warzone
from universe.jump.docking import Dock, DockFinder
from universe.jump.losses import SystemLosses
from universe.jump.pilot import JumpSkills
from universe.jump.routing import NoRoute, find_route, flies
from universe.jump.starmap import Ship, StarMap, System, distance_ly

# A departure this long past still means today: the pilot is reading the
# page while they jump.
STILL_TODAY = timedelta(minutes=30)
ROUND_TO = 5
# Light years a stop is worth avoiding, among routes with as many jumps. More
# than any detour with as many jumps can cost: a stop without a dock means
# logging off in space, whatever it saves in fuel.
NO_DOCK_COST = 100.0
HELD_COST = 110.0

HIGHSEC = "highsec"
CLOSED = "closed"
SAME_SYSTEM = "same_system"
NO_ROUTE = "no_route"


class RouteProblem(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass
class OtherSystem:
    system: System
    ly_in: float
    ly_on: float
    red: float
    dock: Dock
    capitals_lost: int


@dataclass
class Stop:
    system: System
    ly: float
    dock: Dock
    losses: SystemLosses
    others: list[OtherSystem] = field(default_factory=list)


@dataclass
class Route:
    stops: list[Stop]
    plans: list[timers.Plan]
    chosen: timers.Plan
    total_ly: float
    fuel: int


def departure(leaving: str | None, now: datetime | None = None) -> datetime:
    """The next time the EVE clock says ``HH:MM``; the coming five minutes
    without one."""
    now = now or timezone.now()
    try:
        clock = datetime.strptime(leaving or "", "%H:%M")
    except ValueError:
        late = timedelta(
            minutes=now.minute % ROUND_TO,
            seconds=now.second,
            microseconds=now.microsecond,
        )
        return now - late + timedelta(minutes=ROUND_TO) if late else now
    leaves = now.replace(
        hour=clock.hour, minute=clock.minute, second=0, microsecond=0
    )
    if leaves < now - STILL_TODAY:
        return leaves + timedelta(days=1)
    if leaves > now + timedelta(days=1) - STILL_TODAY:
        return leaves - timedelta(days=1)
    return leaves


class Planner:
    """The page's questions about one ship, asked over one star map."""

    def __init__(
        self,
        universe: StarMap,
        user,
        character,
        ship: Ship,
        skills: JumpSkills,
    ):
        self.universe = universe
        self.ship = ship
        self.skills = skills
        self.reach = skills.reach(ship)
        self.held = warzone.holders()
        self.closed = warzone.closed_to_us(self.held, universe.gates)
        self.docks = DockFinder(universe, user, character, ship, self.closed)

    def _stop_cost(self, system_id: int) -> float:
        status = self.docks.at(system_id).status
        if status == docking.HELD:
            return HELD_COST
        return 0.0 if status == docking.DOCKS else NO_DOCK_COST

    def _systems(
        self, origin: System, destination: System, picked: list[int]
    ) -> list[System]:
        if origin.system_id == destination.system_id:
            raise RouteProblem(SAME_SYSTEM)
        if destination.is_highsec:
            raise RouteProblem(HIGHSEC)
        if not destination.takes_cyno:
            raise RouteProblem(CLOSED)
        ids = [origin.system_id, *picked, destination.system_id]
        # Stops picked for another ship or destination may not fit any more:
        # then the planner picks again.
        if not picked or not flies(self.universe, ids, self.reach):
            try:
                ids = find_route(
                    self.universe,
                    origin,
                    destination,
                    self.reach,
                    self._stop_cost,
                )
            except NoRoute as error:
                raise RouteProblem(NO_ROUTE) from error
        return [self.universe.systems[system_id] for system_id in ids]

    def _others(
        self, before: System, after: System, on_route, lost
    ) -> list[OtherSystem]:
        """Systems in range of the stops before and after a stop, the
        ones that let the ship dock first."""
        onward = self.universe.in_range(after, self.reach)
        rows = []
        for system_id, ly in self.universe.in_range(
            before, self.reach
        ).items():
            if system_id in on_route or system_id not in onward:
                continue
            rows.append(
                OtherSystem(
                    system=self.universe.systems[system_id],
                    ly_in=ly,
                    ly_on=onward[system_id],
                    red=0.0,
                    dock=self.docks.at(system_id),
                    capitals_lost=lost.get(system_id, 0),
                )
            )
        order = [
            docking.DOCKS,
            docking.NOWHERE,
            docking.KICKS_OUT,
            docking.HELD,
        ]
        rows.sort(
            key=lambda row: (
                order.index(row.dock.status),
                row.ly_in + row.ly_on,
                row.system.name,
            )
        )
        return rows

    def route(
        self,
        origin: System,
        destination: System,
        fatigue: float,
        picked: list[int],
        plan_key: str | None,
    ) -> Route:
        systems = self._systems(origin, destination, picked)
        on_route = {system.system_id for system in systems}
        lyears = [distance_ly(a, b) for a, b in zip(systems, systems[1:])]
        died = losses.losses_in(on_route - {origin.system_id})
        lost = losses.capitals_lost()
        stops = [
            Stop(
                system=system,
                ly=ly,
                dock=self.docks.at(system.system_id),
                losses=died.get(system.system_id) or SystemLosses(),
            )
            for system, ly in zip(systems[1:], lyears)
        ]
        multiplier = self.ship.fatigue_multiplier
        plans = timers.plans(
            [ly * multiplier for ly in lyears],
            fatigue,
            # A supercarrier with nowhere to dock doesn't sit out its
            # fatigue in space.
            can_rest=not self.ship.is_supercapital
            or any(stop.dock.ok for stop in stops[:-1]),
        )
        chosen = next(
            (plan for plan in plans if plan.key == plan_key), plans[0]
        )
        for index, stop in enumerate(stops[:-1]):
            stop.others = self._others(
                systems[index],
                systems[index + 2],
                on_route,
                lost,
            )
            for other in stop.others:
                other.red = timers.red_timer(
                    other.ly_in * multiplier,
                    chosen.stops[index].fatigue_before,
                )
        total = sum(lyears)
        return Route(
            stops=stops,
            plans=plans,
            chosen=chosen,
            total_ly=total,
            fuel=round(total * self.skills.fuel_per_ly(self.ship)),
        )

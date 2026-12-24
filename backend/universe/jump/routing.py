"""The stops between two systems."""

from __future__ import annotations

import heapq
import math
from typing import Callable

from universe.jump.starmap import StarMap, System, distance_ly

# One more jump always costs more than any detour in light years and any
# stops without a dock (plan.NO_DOCK_COST).
JUMP_COST = 100_000.0


class NoRoute(Exception):
    pass


def find_route(
    universe: StarMap,
    origin: System,
    destination: System,
    reach: float,
    stop_cost: Callable[[int], float],
) -> list[int]:
    """The fewest jumps from origin to destination, as system ids with both
    ends. Among routes with as many jumps, the shortest one, counting
    ``stop_cost`` light years for each stop on the way."""

    def estimate(system: System) -> float:
        ly = distance_ly(system, destination)
        return math.ceil(round(ly / reach, 9)) * JUMP_COST + ly

    goal = destination.system_id
    best = {origin.system_id: 0.0}
    previous: dict[int, int] = {}
    done = set()
    queue = [(estimate(origin), origin.system_id)]
    while queue:
        _, system_id = heapq.heappop(queue)
        if system_id == goal:
            route = [goal]
            while route[-1] != origin.system_id:
                route.append(previous[route[-1]])
            return route[::-1]
        if system_id in done:
            continue
        done.add(system_id)
        system = universe.systems[system_id]
        for other_id, ly in universe.in_range(system, reach).items():
            if other_id in done:
                continue
            cost = best[system_id] + JUMP_COST + ly
            if other_id != goal:
                cost += stop_cost(other_id)
            if cost < best.get(other_id, math.inf):
                best[other_id] = cost
                previous[other_id] = system_id
                heapq.heappush(
                    queue,
                    (cost + estimate(universe.systems[other_id]), other_id),
                )
    raise NoRoute()


def flies(universe: StarMap, route: list[int], reach: float) -> bool:
    """Whether a picked route can be flown: every leg in range, every stop
    open to a cyno, and no system twice in a row."""
    if any(system_id not in universe.systems for system_id in route):
        return False
    systems = [universe.systems[system_id] for system_id in route]
    if not all(system.takes_cyno for system in systems[1:]):
        return False
    return len(set(route)) == len(route) and all(
        distance_ly(a, b) <= reach for a, b in zip(systems, systems[1:])
    )

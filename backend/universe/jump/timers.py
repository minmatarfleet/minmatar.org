"""Red timers and fatigue, in minutes, along a route.

The rules are EVE's: a jump sets the red timer to the larger of
1 + light years and a tenth of the fatigue before it (30 at most), and the
fatigue to the larger of 10 x (1 + light years) and the old fatigue x
(1 + light years) (5 hours at most). Fatigue runs out in real time.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

MAX_RED = 30.0
MAX_FATIGUE = 300.0
# Under this a jump sets the least fatigue it can, so waiting longer gains
# nothing.
RESTED = 10.0
# Straight through is fine as it is: resting would only cost time.
SHORT_LAST_RED = 5.0
SHORT_FATIGUE = 60.0

STRAIGHT = "straight"
REST_ONE = "rest_one"
REST_ALL = "rest_all"
LEAVE_LATER = "leave_later"
REST_FIRST = "rest_first"


@dataclass
class Timing:
    """One stop, in minutes after the pilot wanted to leave."""

    arrive: float
    red: float
    jump: float | None
    rests: bool
    # When the jump into this stop was made.
    fatigue_before: float


@dataclass
class Plan:
    key: str
    starts: float
    stops: list[Timing] = field(default_factory=list)
    fatigue: float = 0.0
    rest_index: int | None = None

    @property
    def takes(self) -> int:
        return math.ceil(round(self.stops[-1].arrive, 6))

    @property
    def last_red(self) -> float:
        return self.stops[-1].red


def red_timer(effective_ly: float, fatigue: float) -> float:
    return min(MAX_RED, max(1 + effective_ly, fatigue / 10))


def new_fatigue(effective_ly: float, fatigue: float) -> float:
    factor = 1 + effective_ly
    return min(MAX_FATIGUE, max(RESTED * factor, fatigue * factor))


def run(
    key: str,
    legs: list[float],
    fatigue: float,
    rests: frozenset[int] = frozenset(),
    wait_first: bool = False,
) -> Plan:
    """The timers of a route whose legs are effective light years. ``rests``
    are the stops (by index) where the pilot waits for the fatigue to go."""
    starts = max(0.0, fatigue - RESTED) if wait_first else 0.0
    plan = Plan(key=key, starts=starts)
    now = starts
    fatigue = max(0.0, fatigue - starts)
    for index, ly in enumerate(legs):
        before = fatigue
        red = red_timer(ly, before)
        fatigue = new_fatigue(ly, before)
        if index == len(legs) - 1:
            plan.stops.append(Timing(now, red, None, False, before))
            break
        rest = index in rests
        wait = max(red, fatigue - RESTED) if rest else red
        plan.stops.append(Timing(now, red, now + wait, rest, before))
        now += wait
        fatigue = max(0.0, fatigue - wait)
    plan.fatigue = fatigue
    return plan


def plans(
    legs: list[float], fatigue: float, *, can_rest: bool = True
) -> list[Plan]:
    """Up to three ways to fly the same stops, straight through first."""
    straight = run(STRAIGHT, legs, fatigue)
    out = [straight]
    stops = range(len(legs) - 1)
    everywhere = frozenset(stops)
    if fatigue > RESTED:
        # The first jump multiplies what is left, so resting after it gains
        # little: wait before it instead.
        out.append(run(LEAVE_LATER, legs, fatigue, wait_first=True))
        if stops and can_rest:
            out.append(
                run(REST_FIRST, legs, fatigue, everywhere, wait_first=True)
            )
        return out
    short = (
        straight.last_red <= SHORT_LAST_RED
        and straight.fatigue <= SHORT_FATIGUE
    )
    if not stops or not can_rest or short:
        return out
    once = [run(REST_ONE, legs, fatigue, frozenset({i})) for i in stops]
    for index, plan in enumerate(once):
        plan.rest_index = index
    out.append(min(once, key=lambda plan: (plan.takes, plan.last_red)))
    if len(stops) > 1:
        out.append(run(REST_ALL, legs, fatigue, everywhere))
    return out

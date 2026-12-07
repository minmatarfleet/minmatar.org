"""Rank a refinery's reactions and plan one character's slots.

Reads an ``IndustryReactionSnapshot``'s rows (see ``reaction_profit``) and
applies the reactions tracker's rules (the ISK guide's approved design):

- Steady: in profit on at least 9 of every 10 of the last 90 days.
- Depth: slots of the reaction Jita buys each day (its 30-day volume in runs
  over one slot's runs a day). Deep 20+, medium 5-20, shallow 1-5, thin <1.
- Slot plan: 11 slots, filled from the most profitable steady reaction in a
  medium or deep market down, each capped at a tenth of what Jita buys.
- Sections: steady and swings (Jita buys a slot or more a day, in profit
  today), thin (in profit today, Jita buys less than a slot a day) and
  losing (not in profit today).

``mode`` picks today's price: ``sell`` (sell orders) or ``instant`` (sold
to buy orders at once). The 90-day figures don't change with it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

SLOTS = 11
STEADY_SHARE = 0.9
DEPTHS = ((20, "deep"), (5, "medium"), (1, "shallow"), (0, "thin"))
PLAN_MIN_DEPTH = 5
MARKET_SHARE = 0.1
MIN_PLAN_SLOTS = 0.5
MODES = ("sell", "instant")

STEADY = "steady"
SWINGS = "swings"
THIN = "thin"
LOSING = "losing"


@dataclass
class PlanSlot:
    type_id: int
    name: str
    slots: float
    isk_per_day: float


@dataclass
class Plan:
    isk_per_day: float = 0.0
    typical_isk_per_day: float = 0.0
    input_capital: float = 0.0
    slots_used: float = 0.0
    slots: List[PlanSlot] = field(default_factory=list)


def today_net(row: dict, mode: str) -> float:
    if mode == "instant":
        return float(row["net_per_slot_day_instant"])
    return float(row["net_per_slot_day"])


def market_slots(row: dict) -> float:
    runs = float(row.get("runs_per_day_per_slot") or 0)
    if runs <= 0:
        return 0.0
    return float(row.get("market_runs_per_day") or 0) / runs


def depth(slots_a_day: float) -> str:
    return next(name for floor, name in DEPTHS if slots_a_day >= floor)


def is_steady(row: dict) -> bool:
    swing = row.get("swing")
    if not swing or not swing.get("days"):
        return False
    return swing["profit_days"] / swing["days"] >= STEADY_SHARE


def plan_slots(rows: List[dict], mode: str = "sell") -> Plan:
    candidates = sorted(
        (
            r
            for r in rows
            if is_steady(r)
            and market_slots(r) >= PLAN_MIN_DEPTH
            and today_net(r, mode) > 0
        ),
        key=lambda r: -today_net(r, mode),
    )
    plan = Plan()
    left = float(SLOTS)
    for row in candidates:
        slots = min(left, round(market_slots(row) * MARKET_SHARE, 1))
        if slots >= MIN_PLAN_SLOTS:
            slots = round(slots, 1)
            net = today_net(row, mode)
            plan.slots.append(
                PlanSlot(
                    type_id=row["type_id"],
                    name=row["name"],
                    slots=slots,
                    isk_per_day=slots * net,
                )
            )
            plan.isk_per_day += slots * net
            plan.typical_isk_per_day += slots * row["swing"]["median"]
            plan.input_capital += slots * row["input_capital_per_slot"]
            left -= slots
        if left <= 0.05:
            break
    plan.slots_used = round(SLOTS - max(left, 0.0), 1)
    return plan


def section(row: dict, mode: str) -> Optional[str]:
    """Which list a reaction shows in. None: in profit but no 90-day history."""
    if today_net(row, mode) <= 0:
        return LOSING
    if not row.get("swing"):
        return None
    if market_slots(row) < 1:
        return THIN
    return STEADY if is_steady(row) else SWINGS


def ranked_rows(rows: List[dict], mode: str, plan: Plan) -> List[dict]:
    """Rows with their tracker fields, in display order per section."""
    planned: Dict[int, float] = {s.type_id: s.slots for s in plan.slots}
    out = []
    for row in rows:
        slots_a_day = market_slots(row)
        out.append(
            {
                **row,
                "market_slots_per_day": round(slots_a_day, 2),
                "depth": depth(slots_a_day),
                "steady": is_steady(row),
                "section": section(row, mode),
                "today": today_net(row, mode),
                "plan_slots": planned.get(row["type_id"]),
            }
        )

    def order(row: dict):
        name = row["name"]
        sec = row["section"]
        median = (row.get("swing") or {}).get("median", 0)
        if sec in (STEADY, SWINGS):
            shallow = row["market_slots_per_day"] < PLAN_MIN_DEPTH
            return (sec != STEADY, 0, shallow, -median, name)
        if sec == THIN:
            return (2, 0, False, -row["today"], name)
        if sec == LOSING:
            return (3, 0, False, 0, name)
        return (4, 0, False, 0, name)

    return sorted(out, key=order)

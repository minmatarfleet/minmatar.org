"""What we pay a pilot for a sourced item, and what they can make."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from market.helpers.pricing import (
    baseline_book,
    get_volume_weighted_average_by_type_id,
)

USUAL_DAYS = 30
# Jita's broker fee on a buy order for a trader with good skills. A pilot
# with worse ones makes less, so the page says "up to".
BROKER_FEE = 0.015


@dataclass(frozen=True)
class Price:
    buy: int
    sell: int
    usual: int  # the 30-day average
    pay: int

    @property
    def spread_pct(self) -> float:
        return (self.sell - self.buy) / self.buy * 100

    def make(self, pay: int) -> int:
        """What a pilot makes on one, filling at today's best buy price."""
        return max(0, pay - needed_isk(self.buy, 1))


def needed_isk(buy: int, quantity: int) -> int:
    return math.ceil(buy * quantity * (1 + BROKER_FEE))


def prices(type_ids: Iterable[int]) -> dict[int, Price]:
    """Halfway between Jita buy and sell, never above the 30-day average.
    A type missing any of the three has no price, so it can't be posted."""
    ids = list(set(type_ids))
    usual = get_volume_weighted_average_by_type_id(ids, days=USUAL_DAYS)
    out = {}
    for type_id, row in baseline_book(ids).items():
        if not row.buy or not row.sell or not usual.get(type_id):
            continue
        halfway = (row.buy + row.sell) / 2
        out[type_id] = Price(
            buy=int(row.buy),
            sell=int(row.sell),
            usual=usual[type_id],
            pay=min(int(halfway), usual[type_id]),
        )
    return {
        type_id: price
        for type_id, price in out.items()
        if price.buy > 0 and price.pay > 0
    }

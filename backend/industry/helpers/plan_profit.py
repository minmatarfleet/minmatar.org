"""Profit of selling a build plan's output in Jita.

Compares the plan's total cost with the product's Jita sell, split and buy
prices, each moved by an optional percentage (an undercut, a markup, or the
seller's own fees). Sales tax and broker fees aren't taken off.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from industry.helpers.cost_breakdown import jita_sell_unit_prices_by_type_id
from market.helpers.pricing import baseline_book


@dataclass(frozen=True)
class SideProfit:
    side: str
    jita_price_isk: Optional[float] = None
    unit_price_isk: Optional[float] = None
    revenue_isk: Optional[int] = None
    profit_isk: Optional[int] = None
    margin_percent: Optional[float] = None


def _side(
    side: str, price, *, quantity: int, total_cost_isk: int, factor: float
) -> SideProfit:
    if price is None or price <= 0:
        return SideProfit(side)
    unit = float(price) * factor
    revenue = int(round(unit * quantity))
    profit = revenue - int(total_cost_isk)
    return SideProfit(
        side=side,
        jita_price_isk=float(price),
        unit_price_isk=unit,
        revenue_isk=revenue,
        profit_isk=profit,
        margin_percent=(
            round(100.0 * profit / revenue, 2) if revenue > 0 else None
        ),
    )


def plan_profit(
    type_id: int,
    *,
    quantity: int,
    total_cost_isk: int,
    adjust_percent: float = 0.0,
) -> List[SideProfit]:
    """Jita sell, split and buy, in that order.

    Sell is the planner's own Jita sell (the live book, else the Forge
    guide). Split and buy only exist on the live book, so without one they
    have no price: the guide is an average, not what a buyer pays now.
    """
    book = baseline_book([type_id]).get(int(type_id))
    prices = (
        ("sell", jita_sell_unit_prices_by_type_id([type_id]).get(type_id)),
        ("split", book.split if book else None),
        ("buy", book.buy if book else None),
    )
    factor = 1.0 + float(adjust_percent) / 100.0
    return [
        _side(
            side,
            price,
            quantity=quantity,
            total_cost_isk=total_cost_isk,
            factor=factor,
        )
        for side, price in prices
    ]

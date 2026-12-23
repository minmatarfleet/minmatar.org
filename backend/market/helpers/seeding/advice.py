"""The arithmetic behind the advice: how many to bring, at what price, and
how likely they are to sell. Pure functions, no queries."""

from __future__ import annotations

from market.helpers.price_viability import DEFAULT_MAX_MARKUP_PCT

# One day of sales, rounded down to one of these. Low on purpose: advice
# that costs a pilot ISK should err on the small side.
BRING_STEPS = (1, 2, 5, 10, 25, 50, 100, 250, 500, 1000)

SALES_DAYS = 30
RUNNING_LOW_DAYS = 7

# Accounting V, as in industry.helpers.plan_costing. The broker's fee is
# left out: it depends on the pilot's skills and standings.
SALES_TAX_RATE = 0.0337

CHANCE_HIGH = "high"
CHANCE_MEDIUM = "medium"
CHANCE_LOW = "low"

# Weeks of the last 12 whose sales would clear the stock here plus yours.
ITEM_HIGH_WEEKS = 11
ITEM_MEDIUM_WEEKS = 8
# Fits sell a few at a time, so they go by sales in 90 days.
FIT_HIGH_SOLD_90D = 13
FIT_MEDIUM_SOLD_90D = 3


def amount_to_bring(sold_30d: int) -> int:
    """One day of sales, rounded down to a plain amount and at least 1."""
    a_day = sold_30d / SALES_DAYS
    return max((step for step in BRING_STEPS if step <= a_day), default=1)


def item_chance(weeks: list[int], listed: int, bring: int) -> str:
    """Chance to sell ``bring`` more, from the units sold in each week."""
    covered = sum(1 for sold in weeks if sold and sold >= listed + bring)
    if covered >= ITEM_HIGH_WEEKS:
        return CHANCE_HIGH
    return CHANCE_MEDIUM if covered >= ITEM_MEDIUM_WEEKS else CHANCE_LOW


def fit_chance(sold_90d: int) -> str:
    if sold_90d >= FIT_HIGH_SOLD_90D:
        return CHANCE_HIGH
    return CHANCE_MEDIUM if sold_90d >= FIT_MEDIUM_SOLD_90D else CHANCE_LOW


def days_of_supply(listed: int, sold_30d: int) -> int | None:
    """Whole days the stock lasts at the last 30 days' pace. None when
    there is stock and nothing sells."""
    if listed <= 0:
        return 0
    if sold_30d <= 0:
        return None
    return listed * SALES_DAYS // sold_30d


def price_cap(jita: int | None) -> int | None:
    """The most we tell anyone to ask: 20% over Jita."""
    if not jita:
        return None
    return round(jita * (100 + DEFAULT_MAX_MARKUP_PCT) / 100)


def sell_price(cheapest: float | None, jita: int | None) -> int | None:
    """The cheapest price here, held to the cap."""
    cap = price_cap(jita)
    if not cheapest:
        return cap
    return round(cheapest) if cap is None else round(min(cheapest, cap))


def is_overpriced(cheapest: float | None, jita: int | None) -> bool:
    cap = price_cap(jita)
    return bool(cheapest) and cap is not None and cheapest > cap


def after_sales_tax(sell_at: int) -> float:
    return sell_at * (1 - SALES_TAX_RATE)


def loses_isk(sell_at: int | None, jita: int | None) -> bool:
    """True when it loses ISK even with free hauling."""
    if sell_at is None or not jita:
        return False
    return after_sales_tax(sell_at) <= jita


def markup_pct(isk: float, jita_isk: float | None) -> int | None:
    """What buyers paid over the Jita value of the same goods, in %."""
    if not isk or not jita_isk:
        return None
    return round((isk / jita_isk - 1) * 100)

"""Response shapes shared by the market seeding endpoints."""

from typing import Literal

from ninja import Schema

Chance = Literal["high", "medium", "low"]
Haul = Literal["freight", "self"]


class SeedingItem(Schema):
    type_id: int
    item_name: str
    item_type: str
    tech: str
    isk_30d: int
    # Percent over Jita that buyers paid in 30 days. Null: not known.
    markup_30d: int | None = None
    listed: int
    # Whole days the stock lasts. Null: in stock, and nothing sells.
    days_left: int | None = None
    overpriced: bool
    loses_isk: bool
    # Units we want on sale here. Null: no amount is set.
    wanted: int | None = None
    # On the Basic list: running out and likely to sell, or fewer than wanted.
    to_bring: bool


class SeedingFit(Schema):
    fitting_id: int
    fitting_name: str
    ship_id: int
    doctrines: list[str]
    isk_30d: int
    markup_30d: int | None = None
    sold_30d: int
    listed: int
    days_left: int | None = None
    # How many we want on contract here. Null: we don't ask for this fit.
    wanted: int | None = None
    # Fewer on contract than wanted.
    missing: bool
    # On contract under the fit's name, with under 80% of its hull and modules
    # inside: how many, and the lowest and highest match in percent.
    mismatched: int
    match_low: int | None = None
    match_high: int | None = None


class SeedingLine(Schema):
    """One item or one fit: exactly one of the two ids is set."""

    type_id: int | None = None
    fitting_id: int | None = None
    # Null: suggest an amount.
    quantity: int | None = None


class SeedingQuoteLine(Schema):
    type_id: int | None = None
    fitting_id: int | None = None
    name: str
    icon_type_id: int
    quantity: int
    chance: Chance
    sell_at: int | None = None
    # After sales tax, before hauling. Null: a part has no Jita price.
    makes: int | None = None


class SeedingQuoteResponse(Schema):
    lines: list[SeedingQuoteLine]
    volume_m3: float
    buy: int | None = None
    # Null: no alliance freight to this market, or the cost isn't known.
    freight: int | None = None
    makes_by_freight: int | None = None
    makes_by_self: int | None = None
    # Ready to paste in Multibuy, with fits taken apart.
    jita_list: str

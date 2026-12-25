"""Where a built item can be sold, for how much, and what selling costs.

Three ways: our staging market, a sell order in Jita, and straight to the
buy orders in Jita, which pay less but at once and without a broker.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import timedelta
from typing import Dict, Optional

from django.db.models import DecimalField, F, Min, Sum
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.models import EveLocation
from industry.helpers.build_options import JITA, JITA_BUY, STAGING
from industry.helpers.cost_breakdown import jita_sell_unit_prices_by_type_id
from industry.helpers.plan_costing import DEFAULT_SALES_TAX_RATE
from market.helpers.pricing import baseline_book
from market.helpers.restock import restock_location
from market.models import EveMarketInferredSale
from market.models.item import EveMarketItemOrder

# Sales tax and broker fees, taken off what a sell order brings in.
SELLING_FEES_PERCENT = 5.0
# A buy order takes no broker, so only the sales tax.
BUY_ORDER_FEES_PERCENT = round(DEFAULT_SALES_TAX_RATE * 100, 2)
SALES_DAYS = 28


@dataclass(frozen=True)
class SellMarket:
    """Where the item is sold, and how fast it goes."""

    # The staging market's system, or None when it is sold in Jita.
    system_name: Optional[str]
    unit_price_isk: Optional[float]
    # Units sold there in the last SALES_DAYS. None in Jita.
    sold: Optional[int] = None
    key: str = JITA
    fees_percent: float = SELLING_FEES_PERCENT

    def days_to_sell(self, quantity: int) -> Optional[int]:
        """At the pace of the last SALES_DAYS. None without sales."""
        if not self.sold:
            return None
        return math.ceil(quantity * SALES_DAYS / self.sold)

    def after_fees_isk(self, quantity: int) -> Optional[int]:
        """What a batch brings in. None without a price."""
        if not self.unit_price_isk:
            return None
        gross = self.unit_price_isk * quantity
        return int(gross * (1 - self.fees_percent / 100))


def _recent_sales(location: EveLocation):
    return EveMarketInferredSale.objects.filter(
        location=location,
        inferred_at__gte=timezone.now() - timedelta(days=SALES_DAYS),
    )


def _staging_market(eve_type: EveType) -> Optional[SellMarket]:
    """The lowest price at our market, else what it sold for lately. No
    price for an item that market doesn't trade, None without a market."""
    location = restock_location()
    if location is None:
        return None
    totals = (
        _recent_sales(location)
        .filter(item=eve_type)
        .aggregate(
            units=Sum("quantity"),
            isk=Sum(
                F("quantity") * F("price"),
                output_field=DecimalField(max_digits=40, decimal_places=2),
            ),
        )
    )
    sold = int(totals["units"] or 0)
    price = EveMarketItemOrder.objects.filter(
        location=location, item=eve_type, is_buy_order=False
    ).aggregate(lowest=Min("price"))["lowest"]
    if price is None and sold:
        price = totals["isk"] / sold
    return SellMarket(
        system_name=location.solar_system_name,
        unit_price_isk=float(price) if price else None,
        sold=sold,
        key=STAGING,
    )


def sell_markets(eve_type: EveType) -> Dict[str, SellMarket]:
    """Every way to sell the item, by key."""
    sell = jita_sell_unit_prices_by_type_id([eve_type.id]).get(eve_type.id)
    # Only the live book: a guide price is no buyer.
    book = baseline_book([eve_type.id]).get(eve_type.id)
    buy = book.buy if book else None
    markets = {
        JITA: SellMarket(None, float(sell) if sell else None),
        JITA_BUY: SellMarket(
            None,
            float(buy) if buy else None,
            key=JITA_BUY,
            fees_percent=BUY_ORDER_FEES_PERCENT,
        ),
    }
    staging = _staging_market(eve_type)
    return {STAGING: staging, **markets} if staging else markets


def pick_market(
    markets: Dict[str, SellMarket], sell_in: str, *, is_reaction: bool = False
) -> SellMarket:
    """The market a pilot chose. "" is where the item usually sells: Jita for
    reactions, else the staging market. What that market doesn't trade sells
    in Jita."""
    if not sell_in:
        sell_in = JITA if is_reaction else STAGING
    market = markets.get(sell_in)
    if market is None or (sell_in == STAGING and not market.unit_price_isk):
        return markets[JITA]
    return market

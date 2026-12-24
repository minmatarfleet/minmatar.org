"""What fitting orders still have to buy, for features outside the tool."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from types import SimpleNamespace

from django.utils import timezone

from market.helpers.fitting_buy_allocations import effective_buy_map
from market.models import FittingBuyOrder, FittingBuyOrderItem
from market.models.fitting_buy_order import FittingBuyOrderStatus

# A draft nobody touched for this long isn't being bought.
FORGOTTEN_AFTER = timedelta(days=30)


@dataclass(frozen=True)
class OrderNeeds:
    owner_id: int
    units: dict[int, int]


def order_needs() -> list[OrderNeeds]:
    """Units per type of every draft order, with the owner's swaps applied,
    the oldest order first. Once the owner copied the Multibuy the order
    waits for fitting: they have bought it. Not before the owner said what
    they have (`stock_paste`, empty for nothing): until then the order wants
    everything."""
    buy: dict[int, dict[int, int]] = defaultdict(dict)
    for order_id, type_id, quantity in FittingBuyOrderItem.objects.filter(
        order__status=FittingBuyOrderStatus.DRAFT,
        order__stock_paste__isnull=False,
        order__updated_at__gte=timezone.now() - FORGOTTEN_AFTER,
        buy_qty__gt=0,
    ).values_list("order_id", "eve_type_id", "buy_qty"):
        buy[order_id][type_id] = quantity
    return [
        OrderNeeds(
            owner_id=order.owner_id,
            units=effective_buy_map(
                order, SimpleNamespace(buy=buy[order.pk], spare_stock={})
            ),
        )
        for order in FittingBuyOrder.objects.filter(pk__in=buy).order_by(
            "created_at", "pk"
        )
    ]

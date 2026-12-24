"""Make a fitting buy order: the Create order page and the Fittings tab."""

from __future__ import annotations

from django.db import transaction

from fittings.models import EveFitting
from market.helpers.fitting_buy_check import ensure_jita_check
from market.helpers.fitting_buy_custom import CustomFit
from market.helpers.fitting_buy_plan import sync_order_items
from market.models.fitting_buy_order import (
    FittingBuyOrder,
    FittingBuyOrderLine,
)


def create_fitting_buy_order(
    user,
    *,
    fittings: list[tuple[EveFitting, int]],
    custom_fits: list[tuple[CustomFit, int]],
    notes: str = "",
    include_hull: bool = False,
    industry_order=None,
) -> FittingBuyOrder:
    """Create the order from checked fits and quantities, and start its
    Jita check."""
    with transaction.atomic():
        order = FittingBuyOrder.objects.create(
            owner=user,
            notes=notes,
            include_hull=include_hull,
            stock_paste=None,
            industry_order=industry_order,
        )
        for index, (fitting, quantity) in enumerate(fittings):
            FittingBuyOrderLine.objects.update_or_create(
                order=order,
                fitting=fitting,
                defaults={"quantity": quantity, "sort_order": index},
            )
        for index, (fit, quantity) in enumerate(
            custom_fits, start=len(fittings)
        ):
            FittingBuyOrderLine.objects.create(
                order=order,
                fitting=None,
                custom_eft=fit.eft,
                custom_name=fit.fit_name[:255],
                custom_ship_id=fit.ship_id,
                quantity=quantity,
                sort_order=index,
            )
        sync_order_items(order)
    ensure_jita_check(order, user, quiet=True)
    return order

"""
The Fittings tab of an industry order (#3891).

Opens the fitting orders tool (``market.FittingBuyOrder``) with the order's
ships filled in. The pilot does all of the work: nothing here buys, moves or
fits anything.

Who has ships there follows each line:

- **Fitting included** is on: a builder, for the ships they claimed and
  haven't delivered, with the line's fit.
- It is off: the order's owner (whose character it is for, or who submitted
  it), for the whole line. They pick a fit.

A fulfilled order has no ships left to fit; the lists made before stay.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from fittings.eft import item_quantities, parse_eft_header
from fittings.models import EveDoctrineFitting, EveFitting
from industry.models import (
    IndustryOrder,
    IndustryOrderItem,
    IndustryOrderItemAssignment,
)
from market.helpers.contract_match import eft_type_quantities_bulk
from market.helpers.fitting_buy_custom import (
    SHIP_CATEGORY_ID,
    normalize_eft,
    resolve_custom_fit,
)
from market.helpers.fitting_buy_guide import resolve_guide_step
from market.models.fitting_buy_order import (
    FittingBuyOrder,
    FittingBuyOrderStatus,
)
from market.ship_orders.pricing import jita_prices

# Working out a list's step takes about five queries once its stock is saved,
# so this bounds the tab. Older lists stay on Fitting orders.
MAX_LISTS = 20


@dataclass
class FitChoice:
    name: str
    eft: str
    # None for the fit the line asks for.
    fitting: EveFitting | None = None
    # One ship's fitting in Jita, hull not counted. None: a part has no price.
    isk: int | None = None


@dataclass
class ShipToFit:
    item: IndustryOrderItem
    quantity: int
    fits: list[FitChoice] = field(default_factory=list)


def is_order_owner(user, order: IndustryOrder) -> bool:
    if order.created_by_id == user.pk:
        return True
    return order.character is not None and order.character.user_id == user.pk


def _quantities(user, order: IndustryOrder) -> list[ShipToFit]:
    """The viewer's ships on the order, without their fits."""
    if order.fulfilled_at is not None:
        return []
    items = order.items.filter(
        eve_type__eve_group__eve_category_id=SHIP_CATEGORY_ID
    ).select_related("eve_type")
    claimed: Counter = Counter()
    for (
        item_id,
        quantity,
        delivered,
    ) in IndustryOrderItemAssignment.objects.filter(
        order_item__order=order, character__user=user
    ).values_list(
        "order_item_id", "quantity", "delivered_quantity"
    ):
        claimed[item_id] += max(0, quantity - delivered)
    owner = is_order_owner(user, order)
    ships = []
    for item in items:
        if item.fitting_included:
            quantity = claimed[item.pk]
        else:
            quantity = item.quantity if owner else 0
        if quantity > 0:
            ships.append(ShipToFit(item=item, quantity=quantity))
    return ships


def has_fittings_tab(user, order: IndustryOrder) -> bool:
    return bool(_quantities(user, order)) or _lists(user, order).exists()


def _site_fits(ship_ids: set[int]) -> dict[int, list[FitChoice]]:
    """Hull -> its site fits, the ones in a doctrine first."""
    fittings = list(
        EveFitting.objects.filter(ship_id__in=ship_ids).order_by("name", "pk")
    )
    in_doctrine = set(
        EveDoctrineFitting.objects.filter(
            fitting__in=fittings, doctrine__deleted__isnull=True
        ).values_list("fitting_id", flat=True)
    )
    fittings.sort(key=lambda fitting: fitting.pk not in in_doctrine)
    fits: dict[int, list[FitChoice]] = {}
    for fitting in fittings:
        fits.setdefault(fitting.ship_id, []).append(
            FitChoice(
                name=fitting.name,
                eft=fitting.eft_format or "",
                fitting=fitting,
            )
        )
    return fits


def _price(ships: list[ShipToFit]) -> None:
    """Set the Jita price of every fit, with one look-up for all."""
    fits = {
        (ship.item.pk, index): (ship.item.eve_type_id, fit)
        for ship in ships
        for index, fit in enumerate(ship.fits)
    }
    contents = eft_type_quantities_bulk(
        {key: fit.eft for key, (_, fit) in fits.items()}
    )
    prices = jita_prices(
        {type_id for parts in contents.values() for type_id in parts}
    )
    for key, (hull_id, fit) in fits.items():
        parts = contents[key]
        # A name the site doesn't know would leave a part out of the price.
        known = len(parts) == len(item_quantities(fit.eft))
        parts.pop(hull_id, None)
        if known and all(type_id in prices for type_id in parts):
            fit.isk = math.ceil(
                sum(
                    prices[type_id] * count for type_id, count in parts.items()
                )
            )


def ships_to_fit(
    user, order: IndustryOrder, *, priced: bool = True
) -> list[ShipToFit]:
    ships = _quantities(user, order)
    site_fits = _site_fits(
        {
            ship.item.eve_type_id
            for ship in ships
            if not ship.item.fitting_included
        }
    )
    for ship in ships:
        if ship.item.fitting_included:
            eft = normalize_eft(ship.item.fit_eft)
            _, fit_name = parse_eft_header(eft)
            name = fit_name or ship.item.eve_type.name
            ship.fits = [FitChoice(name=name, eft=eft)]
        else:
            ship.fits = site_fits.get(ship.item.eve_type_id, [])
    if priced:
        _price(ships)
    return ships


def _lists(user, order: IndustryOrder):
    return FittingBuyOrder.objects.filter(
        owner=user, industry_order=order
    ).exclude(status=FittingBuyOrderStatus.ARCHIVED)


def purchase_lists(
    user, order: IndustryOrder
) -> list[tuple[FittingBuyOrder, str]]:
    """The viewer's own lists on the order, newest first, with their step."""
    rows = (
        _lists(user, order)
        .prefetch_related("lines__fitting")
        .order_by("-created_at", "-pk")[:MAX_LISTS]
    )
    return [(row, resolve_guide_step(row)) for row in rows]


def chosen_fits(user, order: IndustryOrder, lines):
    """
    Check the lines a pilot sent against their ships on the order. Returns
    ``(fittings, custom_fits, error)``, the two lists as
    ``create_fitting_buy_order`` takes them.
    """
    ships = {
        ship.item.pk: ship for ship in ships_to_fit(user, order, priced=False)
    }
    fittings: list = []
    custom_fits: list = []
    if not lines:
        return [], [], "Pick at least one ship."
    if len({line.item_id for line in lines}) != len(lines):
        return [], [], "Send each ship once."
    for line in lines:
        ship = ships.get(line.item_id)
        if ship is None:
            return [], [], "You have no ships to fit on that line."
        name = ship.item.eve_type.name
        if not 1 <= line.quantity <= ship.quantity:
            return [], [], f"{name}: pick between 1 and {ship.quantity} ships."
        if ship.item.fitting_included:
            fit = resolve_custom_fit(ship.fits[0].eft)
            if not fit.ok:
                return [], [], f"{name}: {fit.error}"
            custom_fits.append((fit, line.quantity))
            continue
        fitting = next(
            (
                fit.fitting
                for fit in ship.fits
                if fit.fitting.pk == line.fitting_id
            ),
            None,
        )
        if fitting is None:
            return [], [], f"Pick a fit for the {name}."
        fittings.append((fitting, line.quantity))
    return fittings, custom_fits, ""

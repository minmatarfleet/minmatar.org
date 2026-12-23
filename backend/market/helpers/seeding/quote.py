"""What a seeding order costs in Jita, to haul, and what it makes."""

from __future__ import annotations

import math

from ninja.errors import HttpError

from eveonline.models import EveLocation
from freight.helpers.pricing import (
    route_cost_isk,
    route_max_collateral,
    route_max_m3,
)
from freight.models import EveFreightRoute
from market.helpers.pricing import baseline_location
from market.helpers.seeding import advice
from market.helpers.seeding.fits import rows_for_fits
from market.helpers.seeding.items import rows_for_types

MAX_LINES = 100
MAX_QUANTITY = 1_000_000


def freight_route(location: EveLocation) -> EveFreightRoute | None:
    """The alliance's public route from Jita to the market, if it has one."""
    baseline = baseline_location()
    if baseline is None:
        return None
    return (
        EveFreightRoute.objects.available()
        .visible_to(None)
        .filter(origin_location=baseline, destination_location=location)
        .first()
    )


def freight_isk(
    route: EveFreightRoute, volume_m3: float, collateral: int
) -> int:
    """The reward for the haul, in as many contracts as the route needs."""
    contracts = 1
    for amount, most in (
        (volume_m3, route_max_m3(route)),
        (collateral, route_max_collateral(route)),
    ):
        if most:
            contracts = max(contracts, math.ceil(amount / most))
    return contracts * route_cost_isk(
        route,
        math.ceil(volume_m3 / contracts),
        math.ceil(collateral / contracts),
    )


def _check(lines: list[dict]) -> None:
    if not lines:
        raise HttpError(400, "Pick at least one item or fit.")
    if len(lines) > MAX_LINES:
        raise HttpError(400, f"Pick at most {MAX_LINES} items and fits.")
    picked = set()
    for line in lines:
        if (line["type_id"] is None) == (line["fitting_id"] is None):
            raise HttpError(400, "Each line is one item or one fit.")
        key = (line["type_id"], line["fitting_id"])
        if key in picked:
            raise HttpError(400, "The same item or fit is on two lines.")
        picked.add(key)
        quantity = line["quantity"]
        if quantity is not None and not 1 <= quantity <= MAX_QUANTITY:
            raise HttpError(400, f"Bring between 1 and {MAX_QUANTITY:,}.")


def _quote_line(line: dict, row: dict) -> dict:
    is_item = line["type_id"] is not None
    quantity = line["quantity"] or row["bring"]
    jita, sell_at = row["jita_price"], row["sell_at"]
    makes = None
    if jita is not None and sell_at is not None:
        # Alliance contracts pay no sales tax.
        each = advice.after_sales_tax(sell_at) if is_item else sell_at
        makes = round(quantity * (each - jita))
    return {
        "type_id": line["type_id"],
        "fitting_id": line["fitting_id"],
        "name": row["item_name"] if is_item else row["fitting_name"],
        "icon_type_id": row["type_id"] if is_item else row["ship_id"],
        "quantity": quantity,
        "chance": (
            advice.item_chance(row["weeks"], row["listed"], quantity)
            if is_item
            else row["chance"]
        ),
        "sell_at": sell_at,
        "buy": quantity * jita if jita is not None else None,
        "makes": makes,
        "volume_m3": quantity * row["volume_m3"],
        # What goes on the Jita shopping list.
        "parts": (
            [{"item_name": row["item_name"], "quantity": quantity}]
            if is_item
            else [
                {
                    "item_name": part["item_name"],
                    "quantity": quantity * part["quantity"],
                }
                for part in row["parts"]
            ]
        ),
    }


def _jita_list(lines: list[dict]) -> str:
    """A Multibuy paste: each item once, fits taken apart."""
    totals: dict[str, int] = {}
    for line in lines:
        for part in line["parts"]:
            name = part["item_name"]
            totals[name] = totals.get(name, 0) + part["quantity"]
    return "\n".join(f"{name} {units}" for name, units in totals.items())


def seeding_quote(
    location: EveLocation, lines: list[dict], *, drop_unknown: bool = False
) -> dict:
    """Price the lines. A line without a quantity gets our suggestion.

    ``drop_unknown`` leaves out an item or fit we no longer know, for an
    order that is already saved.
    """
    _check(lines)
    items = {line["type_id"] for line in lines if line["type_id"] is not None}
    fits = {line["fitting_id"] for line in lines if line["type_id"] is None}
    item_rows = rows_for_types(location, items) if items else {}
    fit_rows = rows_for_fits(location, fits) if fits else {}

    quoted = []
    for line in lines:
        row = (
            item_rows.get(line["type_id"])
            if line["type_id"] is not None
            else fit_rows.get(line["fitting_id"])
        )
        if row is not None:
            quoted.append(_quote_line(line, row))
        elif not drop_unknown:
            raise HttpError(404, "We don't know one of these items or fits.")

    known = all(line["makes"] is not None for line in quoted)
    buy = sum(line["buy"] for line in quoted) if known else None
    makes = sum(line["makes"] for line in quoted) if known else None
    volume = sum(line["volume_m3"] for line in quoted)
    route = freight_route(location)
    freight = (
        freight_isk(route, volume, buy) if route and buy is not None else None
    )
    return {
        "lines": quoted,
        "volume_m3": round(volume, 2),
        "buy": buy,
        "freight": freight,
        "makes_by_freight": (
            makes - freight
            if makes is not None and freight is not None
            else None
        ),
        "makes_by_self": makes,
        "jita_list": _jita_list(quoted),
    }

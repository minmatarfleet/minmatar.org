"""Where ships can be ordered to, and what a fit costs there."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.models import EveLocation
from fittings.eft import item_quantities
from fittings.models import EveDoctrineFitting
from freight.helpers.pricing import (
    millions_to_isk,
    route_max_m3,
)
from freight.models import EveFreightRoute
from industry.helpers.freight_costs import eve_type_volume_m3
from market.helpers.contract_match import eft_type_quantities_bulk
from market.helpers.pricing import (
    baseline_book,
    baseline_location,
    get_prices_by_type_id,
)
from market.helpers.seeding.fits import on_contract
from market.models import ShipOrderSettings

# How long the steps take, for the day an order should be ready: a supplier
# finds it, buys the parts, and the route's hauler delivers them.
DAYS_TO_TAKE = 2
DAYS_TO_BUY = 1


def today() -> date:
    """The EVE day."""
    return timezone.now().date()


# Places


@dataclass(frozen=True)
class Destination:
    location: EveLocation
    name: str
    route: EveFreightRoute


def _place_name(location: EveLocation, per_system: Counter) -> str:
    if per_system[location.solar_system_id] == 1:
        return location.solar_system_name
    return location.short_name or location.location_name


def freight_places() -> dict[int, str]:
    """What pilots call each freight location: its system, or its short name
    where a system has two."""
    rows = list(EveLocation.objects.filter(freight_active=True))
    per_system = Counter(row.solar_system_id for row in rows)
    return {row.location_id: _place_name(row, per_system) for row in rows}


def destinations(user) -> list[Destination]:
    """Where the alliance's freight goes from Jita by volume, staging first.

    Only standard routes priced per m³: a ship's share of a flat fee would
    depend on the rest of the order.
    """
    baseline = baseline_location()
    if baseline is None:
        return []
    names = freight_places()
    routes = (
        EveFreightRoute.objects.available()
        .visible_to(user)
        .filter(
            origin_location=baseline,
            route_type=EveFreightRoute.RouteType.RATE,
        )
        .select_related("destination_location")
        .order_by("id")
    )
    found: dict[int, Destination] = {}
    for route in routes:
        place = route.destination_location
        found.setdefault(
            place.location_id,
            Destination(place, names[place.location_id], route),
        )
    return sorted(
        found.values(),
        key=lambda row: (not row.location.staging_active, row.name),
    )


def ready_on(route_days: int, starts: date | None = None) -> date:
    """When ships ordered today, or taken on ``starts``, should be there."""
    begins = starts or today() + timedelta(days=DAYS_TO_TAKE)
    return begins + timedelta(days=DAYS_TO_BUY + route_days)


# Fits


@dataclass
class Fit:
    fitting_id: int
    name: str
    ship_id: int
    ship_name: str
    doctrine_ids: list[int]
    parts: dict[int, int] = field(default_factory=dict)
    m3: float = 0
    # None while a part has no price.
    parts_isk: int | None = None


def jita_prices(type_ids) -> dict[int, Decimal]:
    """The lowest sell price on the stored Jita book, else the guide price."""
    ids = {int(type_id) for type_id in type_ids}
    prices = {
        type_id: row.sell
        for type_id, row in baseline_book(ids).items()
        if row.sell
    }
    guide = get_prices_by_type_id(sorted(ids - prices.keys()))
    prices.update(
        {type_id: Decimal(price) for type_id, price in guide.items() if price}
    )
    return prices


def doctrine_fits(fitting_ids: set[int] | None = None) -> dict[int, Fit]:
    """Every doctrine fit a freighter can carry in parts, priced in Jita.

    A hull bigger than one freight contract (a capital) can't be ordered.
    """
    rows = EveDoctrineFitting.objects.filter(
        doctrine__deleted__isnull=True, fitting__deleted__isnull=True
    )
    if fitting_ids is not None:
        rows = rows.filter(fitting_id__in=fitting_ids)
    in_doctrines: dict[int, list[int]] = defaultdict(list)
    fittings = {}
    for row in rows.select_related("fitting").order_by(
        "doctrine__name", "fitting__name"
    ):
        fittings[row.fitting_id] = row.fitting
        if row.doctrine_id not in in_doctrines[row.fitting_id]:
            in_doctrines[row.fitting_id].append(row.doctrine_id)
    contents = eft_type_quantities_bulk(
        {pk: fitting.eft_format or "" for pk, fitting in fittings.items()}
    )
    types = EveType.objects.in_bulk(
        {type_id for parts in contents.values() for type_id in parts}
        | {fitting.ship_id for fitting in fittings.values()}
    )
    prices = jita_prices(types)
    out = {}
    for pk, fitting in fittings.items():
        hull = types.get(fitting.ship_id)
        parts = contents.get(pk, {})
        if hull is None or eve_type_volume_m3(hull) > _largest_m3():
            continue
        # A name the site doesn't know would leave a part out of the price.
        known = len(parts) == len(item_quantities(fitting.eft_format or ""))
        parts.setdefault(fitting.ship_id, 1)
        priced = known and all(type_id in prices for type_id in parts)
        out[pk] = Fit(
            fitting_id=pk,
            name=fitting.name,
            ship_id=fitting.ship_id,
            ship_name=hull.name,
            doctrine_ids=in_doctrines[pk],
            parts=parts,
            m3=sum(
                eve_type_volume_m3(types[type_id]) * quantity
                for type_id, quantity in parts.items()
            ),
            parts_isk=(
                math.ceil(
                    sum(
                        prices[type_id] * quantity
                        for type_id, quantity in parts.items()
                    )
                )
                if priced
                else None
            ),
        )
    return out


def on_contract_there(location: EveLocation) -> dict[int, int]:
    """Fit -> contracts up at the destination. Only places whose contracts
    the market tasks read have any."""
    return dict(
        on_contract(location)
        .values_list("fitting_id")
        .annotate(count=Count("pk"))
        .order_by()
    )


# The price


def _largest_m3() -> int:
    """What one contract on a per-m³ route carries."""
    return route_max_m3(
        EveFreightRoute(route_type=EveFreightRoute.RouteType.RATE)
    )


def unit_freight(route: EveFreightRoute, fit: Fit) -> int:
    """One ship's share of the freight. The route charges by volume and
    collateral, so shares add up as long as the minimum fee is covered."""
    return math.ceil(
        fit.m3 * route.isk_per_m3
        + (fit.parts_isk or 0) * (route.collateral_modifier or 0)
    )


def unit_price(
    route: EveFreightRoute, fit: Fit, settings: ShipOrderSettings
) -> int:
    """Parts and freight, with what the supplier makes on top."""
    cost = Decimal((fit.parts_isk or 0) + unit_freight(route, fit))
    return math.ceil(cost * (1 + Decimal(settings.markup_pct) / 100))


def minimum_m3(route: EveFreightRoute) -> int:
    """The volume that covers the route's minimum fee."""
    if not route.isk_per_m3:
        return 0
    return math.ceil(
        millions_to_isk(route.min_fee_millions or 0) / route.isk_per_m3
    )

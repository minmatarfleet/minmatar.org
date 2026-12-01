"""Freeform freight quotes: any bank system to any other, priced from cost.

The formula and its settings are described in ``docs/freight/pricing.md``.
A core route on the same lane wins over the freeform price.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Optional

from eveuniverse.models import EveStation

from eveonline.models import EveLocation
from freight.helpers.permissions import can_view_shadow_contracts
from freight.helpers.pricing import (
    millions_to_isk,
    route_collateral_fee,
    route_cost_isk,
    route_max_collateral,
    route_max_m3,
)
from freight.models import (
    EveFreightRoute,
    FreightBlockedStationType,
    FreightPricingSettings,
    FreightServiceCorporation,
    FreightSystem,
)
from market.helpers.pricing import baseline_book, get_prices_by_type_id
from groups.helpers.feature_access import can_use_feature
from tribes.models import TribeGroupMembership
from universe.access import member_corporation_ids

LY_IN_METRES = 9_460_730_472_580_800

HELIUM_ISOTOPES = 16274
OXYGEN_ISOTOPES = 17887
NITROGEN_ISOTOPES = 17888
HYDROGEN_ISOTOPES = 17889
ISOTOPE_TYPE_IDS = (
    HELIUM_ISOTOPES,
    NITROGEN_ISOTOPES,
    OXYGEN_ISOTOPES,
    HYDROGEN_ISOTOPES,
)
# Used only when no Jita price is stored for any isotope (a fresh database).
FALLBACK_ISOTOPE_PRICE = 730

# PushX JF service (pushx.net/rates.php, read 2026-11-30).
PUSHX_BASE = 200_000_000
PUSHX_PER_SYSTEM = 100_000_000
PUSHX_FREE_COLLATERAL = 5_000_000_000
PUSHX_MAX_COLLATERAL_FEE = 850_000_000


class FreightQuoteError(Exception):
    """A quote that can't be made. ``code`` is stable for the website."""

    MESSAGES = {
        "unknown_location": "We can't find that station or structure.",
        "same_system": "Pick two different systems.",
        "system_not_served": "We don't deliver there.",
        "station_blocked": "Jump freighters can't dock at this station.",
        "too_large": "That's more than one jump freighter load.",
        "collateral_over_cap": "Collateral is over the limit for this route.",
        "no_path": "No jump route reaches that system.",
        "not_service_corporation": (
            "That corporation doesn't get corporation service, or you're "
            "not in it."
        ),
        "urgent_needs_corporation": "Only corporation hauls can be urgent.",
        "urgent_not_allowed": (
            "Only freight managers and fleet commanders can mark a haul "
            "urgent."
        ),
    }

    def __init__(self, code: str, message: Optional[str] = None):
        self.code = code
        self.message = message or self.MESSAGES[code]
        super().__init__(self.message)


# --- Fuel and range ---------------------------------------------------------


def fuel_per_ly(settings: FreightPricingSettings) -> float:
    """Isotopes per light year at the priced skills (3,600 at IV/IV)."""
    return (
        settings.base_fuel_per_ly
        * (1 - 0.1 * settings.jfc_level)
        * (1 - 0.1 * settings.jf_level)
    )


def jump_range_ly(settings: FreightPricingSettings) -> float:
    """Jump freighter range at the priced Jump Drive Calibration level."""
    return 5 * (1 + 0.2 * settings.jdc_level)


def isotope_price() -> float:
    """The most expensive isotope at Jita: stored sell, else history."""
    book = baseline_book(ISOTOPE_TYPE_IDS)
    prices = [
        float(row.sell) for row in book.values() if row.sell and row.sell > 0
    ]
    if not prices:
        prices = [
            float(price)
            for price in get_prices_by_type_id(list(ISOTOPE_TYPE_IDS)).values()
            if price and price > 0
        ]
    return max(prices) if prices else float(FALLBACK_ISOTOPE_PRICE)


def leg_fuel_isk(ly: float, settings, price: float) -> float:
    return ly * fuel_per_ly(settings) * price


def distance_ly(a: FreightSystem, b: FreightSystem) -> float:
    return math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) / LY_IN_METRES


# --- Pathfinding ------------------------------------------------------------


@dataclass
class Leg:
    origin: FreightSystem
    destination: FreightSystem
    ly: float


@dataclass
class JumpPath:
    origin: FreightSystem
    destination: FreightSystem
    legs: list[Leg] = field(default_factory=list)
    highsec_gates: int = 0

    @property
    def total_ly(self) -> float:
        return sum(leg.ly for leg in self.legs)

    @property
    def cynos(self) -> int:
        return len(self.legs)

    @property
    def return_legs(self) -> list[Leg]:
        """Legs the empty freighter flies home: it can't jump into highsec."""
        return [
            leg
            for leg in self.legs
            if not leg.origin.is_highsec and not leg.destination.is_highsec
        ]

    def systems(self) -> list[FreightSystem]:
        """Every system on the way, in order, the gate-exit included."""
        out = [self.origin]
        out.extend(leg.destination for leg in self.legs)
        if self.destination.solar_system_id != out[-1].solar_system_id:
            out.append(self.destination)
        return out


def bank_systems() -> dict[int, FreightSystem]:
    return {
        system.solar_system_id: system
        for system in FreightSystem.objects.filter(active=True)
    }


def _jump_target(destination, systems) -> tuple[FreightSystem, int]:
    """Where the freighter lands for this destination, and gates after it."""
    if not destination.is_highsec:
        return destination, 0
    exit_system = systems.get(destination.gate_exit_system_id or 0)
    if exit_system is None or exit_system.is_highsec:
        raise FreightQuoteError("no_path")
    return exit_system, destination.gate_jumps or 0


def _cheapest_previous(origin, target, systems, settings, price):
    """Dijkstra over the bank on fuel + cyno. Returns the back-links."""
    reach = jump_range_ly(settings)
    cyno = millions_to_isk(settings.cyno_fee_millions)
    # Only the start may be highsec: the freighter jumps out of it.
    nodes = [
        system
        for system in systems.values()
        if system.has_position and not system.is_highsec
    ]
    best = {origin.solar_system_id: 0.0}
    previous: dict[int, tuple[FreightSystem, float]] = {}
    queue = [(0.0, origin.solar_system_id, origin)]
    while queue:
        cost, system_id, system = heapq.heappop(queue)
        if system_id == target.solar_system_id:
            break
        if cost > best.get(system_id, math.inf):
            continue
        for other in nodes:
            ly = distance_ly(system, other)
            if other.solar_system_id == system_id or ly > reach:
                continue
            new_cost = cost + leg_fuel_isk(ly, settings, price) + cyno
            if new_cost < best.get(other.solar_system_id, math.inf):
                best[other.solar_system_id] = new_cost
                previous[other.solar_system_id] = (system, ly)
                heapq.heappush(queue, (new_cost, other.solar_system_id, other))
    return previous


def jump_path(
    origin: FreightSystem,
    destination: FreightSystem,
    settings: FreightPricingSettings,
    *,
    price: Optional[float] = None,
    systems: Optional[dict[int, FreightSystem]] = None,
) -> JumpPath:
    """Cheapest jump route over the bank (Dijkstra on fuel + cyno).

    A highsec system is only ever a start point. Arriving at a highsec hub
    means jumping to its gate exit and taking its highsec gates.
    """
    if systems is None:
        systems = bank_systems()
    if price is None:
        price = isotope_price()
    target, gates = _jump_target(destination, systems)
    if not origin.has_position or not target.has_position:
        raise FreightQuoteError("no_path")
    legs: list[Leg] = []
    if target.solar_system_id != origin.solar_system_id:
        previous = _cheapest_previous(origin, target, systems, settings, price)
        if target.solar_system_id not in previous:
            raise FreightQuoteError("no_path")
        cursor = target
        while cursor.solar_system_id != origin.solar_system_id:
            before, ly = previous[cursor.solar_system_id]
            legs.append(Leg(origin=before, destination=cursor, ly=ly))
            cursor = before
        legs.reverse()
    return JumpPath(
        origin=origin, destination=destination, legs=legs, highsec_gates=gates
    )


# --- PushX ------------------------------------------------------------------


def pushx_collateral_fee(collateral: int) -> int:
    """PushX: free to 5B, +50M to 10B, +150M to 15B, +100M per 5B after."""
    if collateral <= PUSHX_FREE_COLLATERAL:
        return 0
    if collateral <= 10_000_000_000:
        return 50_000_000
    steps = math.ceil((collateral - 15_000_000_000) / 5_000_000_000)
    return min(PUSHX_MAX_COLLATERAL_FEE, 150_000_000 + 100_000_000 * steps)


def pushx_estimate(path: JumpPath, collateral: int) -> int:
    """PushX's JF price: 200M + 100M per lowsec/nullsec system on the way."""
    lowsec = {
        system.solar_system_id
        for system in path.systems()
        if not system.is_highsec
    }
    return (
        PUSHX_BASE
        + PUSHX_PER_SYSTEM * len(lowsec)
        + pushx_collateral_fee(collateral)
    )


# --- Customers and locations ------------------------------------------------


FLEET_COMMANDERS_GROUP_CODE = "pulse.fleet-commanders"


def service_corporations_for(user) -> list[FreightServiceCorporation]:
    """Service-list corporations the user has a character in."""
    corporation_ids = member_corporation_ids(user)
    if not corporation_ids:
        return []
    return list(
        FreightServiceCorporation.objects.filter(
            corporation_id__in=corporation_ids
        )
    )


def can_mark_urgent(user) -> bool:
    """Freight managers and Fleet Commanders may flag a haul Urgent."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if can_use_feature(user, "freight.manage"):
        return True
    return TribeGroupMembership.objects.filter(
        user=user,
        tribe_group__code=FLEET_COMMANDERS_GROUP_CODE,
        status=TribeGroupMembership.STATUS_ACTIVE,
    ).exists()


@dataclass
class Place:
    """A station or structure a contract can start or end at."""

    location_id: int
    name: str
    solar_system_id: int
    is_structure: bool
    station_type_id: Optional[int] = None
    station_type_name: str = ""


def blocked_station_types() -> dict[int, FreightBlockedStationType]:
    return {
        row.type_id: row
        for row in FreightBlockedStationType.objects.filter(
            active=True, type_id__isnull=False
        )
    }


def blocked_reason(place: Place, blocked=None) -> Optional[str]:
    """Why a jump freighter won't dock here, or None. Structures never are."""
    if place.is_structure or place.station_type_id is None:
        return None
    if blocked is None:
        blocked = blocked_station_types()
    row = blocked.get(place.station_type_id)
    if row is None:
        return None
    return f"{row.name}: {row.note}" if row.note else row.name


def visible_locations(user):
    """Freight-visible locations: deployment stagings only for the alliance."""
    locations = EveLocation.objects.all()
    if not can_view_shadow_contracts(user):
        locations = locations.filter(deployment_campaign__isnull=True)
    return locations


def _station_place(station: EveStation) -> Place:
    return Place(
        location_id=station.id,
        name=station.name,
        solar_system_id=station.eve_solar_system_id,
        is_structure=False,
        station_type_id=station.eve_type_id,
        station_type_name=getattr(station.eve_type, "name", ""),
    )


def resolve_place(location_id: int, user) -> Place:
    location = visible_locations(user).filter(location_id=location_id).first()
    if location is not None:
        place = Place(
            location_id=location.location_id,
            name=location.location_name,
            solar_system_id=location.solar_system_id,
            is_structure=location.is_structure,
        )
        if not location.is_structure:
            station = (
                EveStation.objects.filter(id=location_id)
                .select_related("eve_type")
                .first()
            )
            if station is not None:
                place.station_type_id = station.eve_type_id
                place.station_type_name = station.eve_type.name
        return place
    station = (
        EveStation.objects.filter(id=location_id)
        .select_related("eve_type")
        .first()
    )
    if station is None:
        raise FreightQuoteError("unknown_location")
    return _station_place(station)


def places_in_system(solar_system_id: int, user) -> list[Place]:
    """Freight structures and NPC stations in a system, stations last."""
    places = {
        location.location_id: Place(
            location_id=location.location_id,
            name=location.location_name,
            solar_system_id=location.solar_system_id,
            is_structure=location.is_structure,
        )
        for location in visible_locations(user).filter(
            solar_system_id=solar_system_id, freight_active=True
        )
    }
    for station in EveStation.objects.filter(
        eve_solar_system_id=solar_system_id
    ).select_related("eve_type"):
        known = places.get(station.id)
        if known is not None:
            known.station_type_id = station.eve_type_id
            known.station_type_name = station.eve_type.name
        else:
            places[station.id] = _station_place(station)
    return sorted(
        places.values(), key=lambda p: (not p.is_structure, p.name.lower())
    )


# --- Quotes -----------------------------------------------------------------

STANDARD = "standard"
CORPORATION = "corporation"


@dataclass
class QuoteOptions:
    """What the pilot picked beside the haul itself."""

    corporation: Optional[FreightServiceCorporation] = None
    express: bool = False
    urgent: bool = False

    @property
    def service(self) -> str:
        return CORPORATION if self.corporation is not None else STANDARD


@dataclass
class FreightQuote:
    kind: str  # core | freeform
    service: str  # standard | corporation
    route_id: Optional[int]
    origin: Place
    destination: Place
    m3: int
    collateral: int
    reward: int
    isk_per_m3: int
    max_m3: Optional[int]
    max_collateral: Optional[int]
    path: Optional[JumpPath] = None
    breakdown: dict = field(default_factory=dict)
    pushx_estimate: Optional[int] = None
    expiration_days: int = 3
    days_to_complete: int = 3
    express: bool = False
    urgent: bool = False
    corporation: Optional[FreightServiceCorporation] = None

    @property
    def savings_pct(self) -> Optional[float]:
        if not self.pushx_estimate:
            return None
        saved = (self.pushx_estimate - self.reward) / self.pushx_estimate
        return round(saved * 100, 1)

    @property
    def contract_title(self) -> str:
        """What goes in the contract's description: the sync reads it."""
        tags = []
        if self.urgent:
            tags.append(URGENT_TAG)
        if self.express:
            tags.append(EXPRESS_TAG)
        return " ".join(tags)


URGENT_TAG = "URGENT"
EXPRESS_TAG = "EXPRESS"


def _check_collateral(collateral: int, cap: Optional[int]) -> None:
    if cap is not None and collateral > cap:
        raise FreightQuoteError("collateral_over_cap")


def core_route_for(origin: Place, destination: Place, user):
    return (
        EveFreightRoute.objects.available()
        .visible_to(user)
        .filter(
            is_core=True,
            origin_location_id=origin.location_id,
            destination_location_id=destination.location_id,
        )
        .first()
    )


def _min_cap(*caps: Optional[int]) -> Optional[int]:
    known = [cap for cap in caps if cap is not None]
    return min(known) if known else None


def _core_quote(route, origin, destination, m3, collateral, ctx):
    settings = ctx["settings"]
    max_m3 = route_max_m3(route)
    cap = _min_cap(
        route_max_collateral(route), settings.standard_max_collateral
    )
    if max_m3 is not None and m3 > max_m3:
        raise FreightQuoteError("too_large")
    _check_collateral(collateral, cap)
    reward = route_cost_isk(route, m3, collateral)
    collateral_fee = route_collateral_fee(route, collateral)
    path = None
    pushx = None
    systems = ctx["systems"]
    a = systems.get(origin.solar_system_id)
    b = systems.get(destination.solar_system_id)
    if a is not None and b is not None and a != b:
        try:
            path = jump_path(
                a, b, settings, price=ctx["price"], systems=systems
            )
            pushx = pushx_estimate(path, collateral)
        except FreightQuoteError:
            path = None
    is_rate = route.route_type == EveFreightRoute.RouteType.RATE
    return FreightQuote(
        kind="core",
        service=STANDARD,
        route_id=route.id,
        origin=origin,
        destination=destination,
        m3=m3,
        collateral=collateral,
        reward=reward,
        isk_per_m3=int(route.isk_per_m3) if is_rate else 0,
        max_m3=max_m3,
        max_collateral=cap,
        path=path,
        breakdown={
            "volume_cost": reward - collateral_fee,
            "collateral": collateral_fee,
        },
        pushx_estimate=pushx,
        expiration_days=route.expiration_days,
        days_to_complete=route.days_to_complete,
    )


def resolve_options(
    user,
    *,
    corporation_id: Optional[int] = None,
    express: bool = False,
    urgent: bool = False,
) -> QuoteOptions:
    """Check the pilot may use what they picked."""
    corporation = None
    if corporation_id:
        corporation = next(
            (
                corp
                for corp in service_corporations_for(user)
                if corp.corporation_id == corporation_id
            ),
            None,
        )
        if corporation is None:
            raise FreightQuoteError("not_service_corporation")
    if urgent:
        if corporation is None:
            raise FreightQuoteError("urgent_needs_corporation")
        if not can_mark_urgent(user):
            raise FreightQuoteError("urgent_not_allowed")
    return QuoteOptions(
        corporation=corporation, express=bool(express), urgent=bool(urgent)
    )


def _apply_options(result: FreightQuote, options: QuoteOptions, settings):
    result.urgent = options.urgent
    result.corporation = options.corporation
    if options.express:
        fee = millions_to_isk(settings.express_fee_millions)
        result.express = True
        result.reward += fee
        result.breakdown["express"] = fee
        result.expiration_days = settings.express_expiration_days
        result.days_to_complete = settings.express_days_to_complete
    return result


def quote(
    origin_location_id: int,
    destination_location_id: int,
    m3: int,
    collateral: int,
    user,
    options: Optional[QuoteOptions] = None,
) -> FreightQuote:
    """Price a haul.

    Corporation service is always at cost. Standard service pays the
    cheaper of the lane's core route and the freeform price.
    """
    options = options or QuoteOptions()
    m3 = max(0, int(m3))
    collateral = max(0, int(collateral))
    origin = resolve_place(origin_location_id, user)
    destination = resolve_place(destination_location_id, user)
    if origin.solar_system_id == destination.solar_system_id:
        raise FreightQuoteError("same_system")
    settings = FreightPricingSettings.load()
    ctx = {"settings": settings, "systems": bank_systems(), "price": None}

    if options.service == CORPORATION:
        result = freeform_quote(
            origin, destination, m3, collateral, service=CORPORATION, ctx=ctx
        )
        return _apply_options(result, options, settings)

    route = core_route_for(origin, destination, user)
    if route is None:
        result = freeform_quote(
            origin, destination, m3, collateral, service=STANDARD, ctx=ctx
        )
        return _apply_options(result, options, settings)
    # A core route on the lane: the customer pays the cheaper of the two.
    ctx["price"] = isotope_price()
    core = core_error = None
    try:
        core = _core_quote(route, origin, destination, m3, collateral, ctx)
    except FreightQuoteError as error:
        core_error = error
    try:
        freeform = freeform_quote(
            origin, destination, m3, collateral, service=STANDARD, ctx=ctx
        )
    except FreightQuoteError:
        if core is None:
            raise core_error  # pylint: disable=raise-missing-from
        return _apply_options(core, options, settings)
    if core is None or freeform.reward < core.reward:
        return _apply_options(freeform, options, settings)
    return _apply_options(core, options, settings)


def freeform_quote(origin, destination, m3, collateral, *, service, ctx):
    settings = ctx["settings"]
    systems = ctx["systems"]
    blocked = blocked_station_types()
    for place in (origin, destination):
        if place.solar_system_id not in systems:
            raise FreightQuoteError("system_not_served")
        reason = blocked_reason(place, blocked)
        if reason:
            raise FreightQuoteError(
                "station_blocked",
                f"Jump freighters can't dock at {place.name} ({reason}).",
            )
    if m3 > settings.capacity_m3:
        raise FreightQuoteError("too_large")
    cap = None if service == CORPORATION else settings.standard_max_collateral
    _check_collateral(collateral, cap)

    price = ctx["price"] if ctx["price"] is not None else isotope_price()
    path = jump_path(
        systems[origin.solar_system_id],
        systems[destination.solar_system_id],
        settings,
        price=price,
        systems=systems,
    )
    isk_per_m3, breakdown = freeform_price(
        path, m3, collateral, service=service, settings=settings, price=price
    )
    reward = breakdown["volume_cost"] + breakdown["collateral"]
    return FreightQuote(
        kind="freeform",
        service=service,
        route_id=None,
        origin=origin,
        destination=destination,
        m3=m3,
        collateral=collateral,
        reward=reward,
        isk_per_m3=isk_per_m3,
        max_m3=settings.capacity_m3,
        max_collateral=cap,
        path=path,
        breakdown=breakdown,
        pushx_estimate=pushx_estimate(path, collateral),
    )


def _collateral_fee(collateral: int, path, *, service, settings) -> int:
    collateral = int(collateral)
    if service == CORPORATION:
        above = max(0, collateral - int(settings.corporation_free_collateral))
        return math.ceil(
            float(settings.corporation_collateral_modifier) * above
        )
    modifier = settings.standard_collateral_modifier
    if path.highsec_gates:
        modifier = max(modifier, settings.highsec_collateral_modifier)
    return math.ceil(float(modifier) * collateral)


def freeform_price(path, m3, collateral, *, service, settings, price):
    """(ISK per m³, cost breakdown) of a freeform haul along a jump path.

    Both price a full jump freighter load whatever the volume. Standard
    service pays the trip (fuel, cynos, gates) plus hauler pay; corporation
    service pays the trip at cost. ``m3`` is unused: kept for callers.
    """
    fuel_out = round(
        sum(leg_fuel_isk(leg.ly, settings, price) for leg in path.legs)
    )
    fuel_back = 0
    if settings.charge_return_leg:
        fuel_back = round(
            sum(
                leg_fuel_isk(leg.ly, settings, price)
                for leg in path.return_legs
            )
        )
    cynos = path.cynos * millions_to_isk(settings.cyno_fee_millions)
    highsec = path.highsec_gates * millions_to_isk(
        settings.highsec_gate_fee_millions
    )
    at_cost = service == CORPORATION
    hauler_pay = (
        0 if at_cost else millions_to_isk(settings.hauler_pay_millions)
    )
    trip_cost = fuel_out + fuel_back + cynos + highsec + hauler_pay
    isk_per_m3 = math.ceil(trip_cost / settings.capacity_m3)
    # Freeform lanes see little traffic, so a contract pays the whole trip:
    # a full load, whatever its volume. Core routes are the per-m³ option.
    volume_cost = trip_cost
    return isk_per_m3, {
        "fuel_out": fuel_out,
        "fuel_back": fuel_back,
        "cynos": cynos,
        "highsec": highsec,
        "hauler_pay": hauler_pay,
        "volume_cost": volume_cost,
        "collateral": _collateral_fee(
            collateral, path, service=service, settings=settings
        ),
    }


def system_freeform_reward(
    origin_system_id: int,
    destination_system_id: int,
    m3: int,
    collateral: int,
) -> Optional[int]:
    """Standard freeform reward between two bank systems, or None.

    For planners: no station checks, no cargo or collateral limits.
    """
    systems = bank_systems()
    origin = systems.get(origin_system_id)
    destination = systems.get(destination_system_id)
    if origin is None or destination is None or origin == destination:
        return None
    settings = FreightPricingSettings.load()
    price = isotope_price()
    try:
        path = jump_path(
            origin, destination, settings, price=price, systems=systems
        )
    except FreightQuoteError:
        return None
    _, breakdown = freeform_price(
        path,
        m3,
        collateral,
        service=STANDARD,
        settings=settings,
        price=price,
    )
    return breakdown["volume_cost"] + breakdown["collateral"]

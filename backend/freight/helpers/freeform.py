"""Freeform freight quotes: any bank system to any other, priced from cost.

The formula and its settings are described in ``docs/freight/pricing.md``.
On a lane with a standard (core) route the pilot pays the cheaper of the
two.
"""

from __future__ import annotations

import copy
import heapq
import logging
import math
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
from datetime import timezone as dt_timezone
from typing import Optional

from django.db.models import Count, Max
from django.utils import timezone
from eveuniverse.models import EveStation

from app.cache import CachedRollup, cache_add
from eveonline.models import EveCorporation, EveLocation
from structures.models import EveStructure
from freight.helpers.contract_kind import fleet_commander_users
from freight.helpers.discounts import (
    QuoteDiscount,
    check_code,
    discount_isk,
    normalize,
)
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
from market.helpers.pricing import (
    baseline_book,
    baseline_location,
    baseline_region_id,
    get_prices_by_type_id,
)
from market.models.history import EveMarketItemHistory
from market.models.location_price import EveMarketItemLocationPrice
from universe.access import member_corporation_ids

logger = logging.getLogger(__name__)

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
# A stored isotope price older than this is logged as stale.
ISOTOPE_PRICE_STALE_AFTER = timedelta(days=3)

# PushX JF collateral steps (pushx.net/rates.php, read 2026-11-30). The base
# and per-system prices are pricing settings.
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
            "Alliance logistics is for the CEOs of its corporations."
        ),
        "urgent_not_allowed": "Only fleet commanders can mark a haul urgent.",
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
    """The most expensive isotope at Jita: stored sell, else history.

    With neither, FALLBACK_ISOTOPE_PRICE. A fallback or an old price is
    logged as a warning (Sentry logs); the price itself is unchanged.
    """
    book = baseline_book(ISOTOPE_TYPE_IDS)
    prices = [
        float(row.sell) for row in book.values() if row.sell and row.sell > 0
    ]
    if prices:
        _warn_if_stale("Jita book", _book_updated_at())
        return max(prices)
    prices = [
        float(price)
        for price in get_prices_by_type_id(list(ISOTOPE_TYPE_IDS)).values()
        if price and price > 0
    ]
    if prices:
        _warn_if_stale("Forge history", _history_updated_at())
        return max(prices)
    _warn_once(
        "fallback",
        "Freight isotope price: no Jita book or history price for any "
        "isotope; quoting fuel at the fallback %s ISK",
        FALLBACK_ISOTOPE_PRICE,
    )
    return float(FALLBACK_ISOTOPE_PRICE)


def _book_updated_at() -> Optional[datetime]:
    baseline = baseline_location()
    if baseline is None:
        return None
    return EveMarketItemLocationPrice.objects.filter(
        location=baseline, item_id__in=ISOTOPE_TYPE_IDS, sell_price__gt=0
    ).aggregate(latest=Max("updated_at"))["latest"]


def _history_updated_at() -> Optional[datetime]:
    latest = EveMarketItemHistory.objects.filter(
        region_id=baseline_region_id(), item_id__in=ISOTOPE_TYPE_IDS
    ).aggregate(latest=Max("date"))["latest"]
    if latest is None:
        return None
    return datetime.combine(latest, time.min, tzinfo=dt_timezone.utc)


def _warn_if_stale(source: str, updated_at: Optional[datetime]) -> None:
    if updated_at is not None and (
        timezone.now() - updated_at <= ISOTOPE_PRICE_STALE_AFTER
    ):
        return
    _warn_once(
        "stale",
        "Freight isotope price: the newest %s price is from %s, older "
        "than %s; quoting fuel at it anyway",
        source,
        updated_at.isoformat() if updated_at else "an unknown date",
        ISOTOPE_PRICE_STALE_AFTER,
    )


def _warn_once(kind: str, message: str, *args) -> None:
    """Log at most once an hour per kind: every quote reads the price."""
    if cache_add(f"freight:isotope-price-warning:{kind}", 1, 3600):
        logger.warning(message, *args)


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


def pushx_estimate(
    path: JumpPath,
    collateral: int,
    settings: Optional[FreightPricingSettings] = None,
) -> int:
    """PushX's JF price: base + a fee per lowsec/nullsec system on the way."""
    settings = settings or FreightPricingSettings.load()
    lowsec = {
        system.solar_system_id
        for system in path.systems()
        if not system.is_highsec
    }
    return (
        millions_to_isk(settings.pushx_base_millions)
        + millions_to_isk(settings.pushx_per_system_millions) * len(lowsec)
        + pushx_collateral_fee(collateral)
    )


# --- Black Frog -------------------------------------------------------------

BLACKFROG_JUMP_LY = 10
BLACKFROG_TIERS = (
    (1_000_000_000, "1b"),
    (4_000_000_000, "4b"),
    (10_000_000_000, "10b"),
)


def blackfrog_estimate(
    origin: FreightSystem,
    destination: FreightSystem,
    m3: int,
    collateral: int,
    settings: FreightPricingSettings,
) -> Optional[int]:
    """Black Frog's JF price, or None where they wouldn't quote.

    One jump is 10 LY or less as the crow flies, two jumps 20 LY. They
    don't quote longer trips, loads over their largest, or more than 10B
    collateral.
    """
    if not origin.has_position or not destination.has_position:
        return None
    if m3 > settings.blackfrog_max_m3:
        return None
    jumps = math.ceil(distance_ly(origin, destination) / BLACKFROG_JUMP_LY)
    if jumps not in (1, 2):
        return None
    for cap, tier in BLACKFROG_TIERS:
        if collateral <= cap:
            millions = getattr(
                settings, f"blackfrog_{jumps}jump_{tier}_millions"
            )
            return millions_to_isk(millions)
    return None


# --- Customers and locations ------------------------------------------------


def service_corporations_for(user) -> list[FreightServiceCorporation]:
    """Alliance logistics corporations one of the user's characters runs.

    Alliance logistics is for CEOs: the contract is issued from the
    corporation, so the pilot must be the one who can issue it.
    """
    corporation_ids = member_corporation_ids(user)
    if not corporation_ids:
        return []
    led = set(
        EveCorporation.objects.filter(
            corporation_id__in=corporation_ids, ceo__user=user
        ).values_list("corporation_id", flat=True)
    )
    if not led:
        return []
    return list(
        FreightServiceCorporation.objects.filter(corporation_id__in=led)
    )


def can_mark_urgent(user) -> bool:
    """Fleet Commanders may flag a haul Urgent: it pings the Freighters."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return fleet_commander_users().filter(user=user).exists()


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


class _AllRoutes:
    """Quote as the freight corporation sees the board: every location and
    standard route, shadow ones included. For checking a contract already
    issued, whose issuer is often not a site user (``reward_check``)."""

    def __repr__(self):
        return "ALL_ROUTES"


# Pass as ``user`` to ``quote``.
ALL_ROUTES = _AllRoutes()


def visible_locations(user):
    """Freight-visible locations: deployment stagings only for the alliance."""
    locations = EveLocation.objects.all()
    if user is ALL_ROUTES:
        return locations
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


def _add_structure_types(places: dict[int, Place]) -> None:
    """Give each structure its hull type (Astrahus, Fortizar...) when we track it."""
    structure_ids = [
        place.location_id for place in places.values() if place.is_structure
    ]
    if not structure_ids:
        return
    for structure_id, type_id, type_name in EveStructure.objects.filter(
        id__in=structure_ids
    ).values_list("id", "type_id", "type_name"):
        place = places[structure_id]
        place.station_type_id = type_id
        place.station_type_name = type_name


# Courier contracts that started or ended at each place in a system, so the
# checkout can default to where pilots usually haul from (Jita IV - Moon 4).
SYSTEM_CONTRACT_COUNTS = CachedRollup(
    key="freight:system-contract-counts:v1:{system_id}",
    ttl=6 * 60 * 60,
    lock_key="freight:system-contract-counts:lock:{system_id}",
    lock_ttl=60,
)


def system_contract_counts(solar_system_id: int) -> dict[int, int]:
    """Location id -> courier contracts that started or ended there."""

    def compute() -> dict[int, int]:
        # pylint: disable=import-outside-toplevel
        from freight.models import FreightContract

        location_ids = set(
            EveStation.objects.filter(
                eve_solar_system_id=solar_system_id
            ).values_list("id", flat=True)
        ) | set(
            EveLocation.objects.filter(
                solar_system_id=solar_system_id
            ).values_list("location_id", flat=True)
        )
        counts: dict[int, int] = {}
        if not location_ids:
            return counts
        # Only contracts everyone may see: the cached order is shared, so
        # shadow (staging) hauls must not lift a station for outsiders.
        contracts = FreightContract.objects.visible_to(None)
        for column in ("start_location_id", "end_location_id"):
            rows = (
                contracts.filter(**{f"{column}__in": location_ids})
                .values(column)
                .annotate(total=Count("pk"))
                .values_list(column, "total")
            )
            for location_id, total in rows:
                counts[location_id] = counts.get(location_id, 0) + total
        return counts

    return SYSTEM_CONTRACT_COUNTS.get_or_compute(
        compute, system_id=solar_system_id
    )


def places_in_system(solar_system_id: int, user) -> list[Place]:
    """Freight structures and NPC stations in a system, the default first.

    Our known locations come first, then wherever the most courier contracts
    started or ended, so picking Jita lands on Jita IV - Moon 4.
    """
    known = set(
        visible_locations(user)
        .filter(solar_system_id=solar_system_id)
        .values_list("location_id", flat=True)
    )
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
        place = places.get(station.id)
        if place is not None:
            place.station_type_id = station.eve_type_id
            place.station_type_name = station.eve_type.name
        else:
            places[station.id] = _station_place(station)
    _add_structure_types(places)
    contracts = system_contract_counts(solar_system_id)
    return sorted(
        places.values(),
        key=lambda p: (
            p.location_id not in known,
            -contracts.get(p.location_id, 0),
            not p.is_structure,
            p.name.lower(),
        ),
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
    discount_code: str = ""
    # When the code is judged; None is now. The reward check passes the
    # time the contract was issued.
    discount_at: Optional[datetime] = None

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
    blackfrog_estimate: Optional[int] = None
    show_savings: bool = True
    isotope_price: float = 0
    fuel_per_ly: float = 0
    expiration_days: int = 3
    days_to_complete: int = 3
    express: bool = False
    urgent: bool = False
    corporation: Optional[FreightServiceCorporation] = None
    # Set when a code was typed, applied or not.
    discount: Optional[QuoteDiscount] = None

    @property
    def return_ly(self) -> float:
        """Light years the empty freighter flies home, when charged."""
        if self.path is None or not self.breakdown.get("fuel_back"):
            return 0.0
        return sum(leg.ly for leg in self.path.return_legs)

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
        if self.discount is not None and not self.discount.error:
            tags.append(self.discount.code)
        return " ".join(tags)


URGENT_TAG = "URGENT"
EXPRESS_TAG = "EXPRESS"


def _check_collateral(collateral: int, cap: Optional[int]) -> None:
    if cap is not None and collateral > cap:
        raise FreightQuoteError("collateral_over_cap")


def core_route_for(origin: Place, destination: Place, user):
    routes = EveFreightRoute.objects.available()
    if user is not ALL_ROUTES:
        routes = routes.visible_to(user)
    return routes.filter(
        is_core=True,
        origin_location_id=origin.location_id,
        destination_location_id=destination.location_id,
    ).first()


def _alliance_route(route) -> EveFreightRoute:
    """The route as alliance logistics pays it: its alliance price per m³."""
    if route.alliance_isk_per_m3 is None:
        return route
    priced = EveFreightRoute(
        **{
            f.attname: getattr(route, f.attname)
            for f in EveFreightRoute._meta.concrete_fields
        }
    )
    priced.isk_per_m3 = route.alliance_isk_per_m3
    return priced


def _core_quote(
    route, origin, destination, m3, collateral, ctx, *, service=STANDARD
):
    settings = ctx["settings"]
    if service == CORPORATION:
        route = _alliance_route(route)
    max_m3 = route_max_m3(route)
    # Standard service: the route's own maximum (None: uncapped). Alliance
    # logistics has no collateral cap.
    cap = None if service == CORPORATION else route_max_collateral(route)
    if max_m3 is not None and m3 > max_m3:
        raise FreightQuoteError("too_large")
    _check_collateral(collateral, cap)
    reward = route_cost_isk(route, m3, collateral)
    collateral_fee = route_collateral_fee(route, collateral)
    if service == CORPORATION:
        # Alliance logistics pays its own collateral rule on every lane.
        volume = reward - collateral_fee
        above = max(0, collateral - int(settings.corporation_free_collateral))
        collateral_fee = math.ceil(
            float(settings.corporation_collateral_modifier) * above
        )
        reward = volume + collateral_fee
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
            pushx = pushx_estimate(path, collateral, settings)
        except FreightQuoteError:
            path = None
    is_rate = route.route_type == EveFreightRoute.RouteType.RATE
    return FreightQuote(
        kind="core",
        service=service,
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
            "min_fee": (
                millions_to_isk(route.min_fee_millions or 0) if is_rate else 0
            ),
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
    discount_code: str = "",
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
    if urgent and not can_mark_urgent(user):
        raise FreightQuoteError("urgent_not_allowed")
    return QuoteOptions(
        corporation=corporation,
        express=bool(express),
        urgent=bool(urgent),
        discount_code=discount_code,
    )


def _comparisons(result: FreightQuote, ctx) -> FreightQuote:
    """Black Frog's price and what checkout shows beside the reward."""
    settings = ctx["settings"]
    systems = ctx["systems"]
    a = systems.get(result.origin.solar_system_id)
    b = systems.get(result.destination.solar_system_id)
    if a is not None and b is not None:
        result.blackfrog_estimate = blackfrog_estimate(
            a, b, result.m3, result.collateral, settings
        )
    result.show_savings = settings.show_savings
    price = ctx["price"] if ctx["price"] is not None else isotope_price()
    ctx["price"] = price
    result.isotope_price = round(price, 2)
    result.fuel_per_ly = fuel_per_ly(settings)
    return result


def _apply_options(result: FreightQuote, options: QuoteOptions, settings):
    result.urgent = options.urgent
    result.corporation = options.corporation
    if options.express:
        fee = millions_to_isk(settings.express_fee_millions)
        result.express = True
        result.reward += fee
        result.breakdown["express"] = fee
        # Compare like with like: the competitors' rush fees on their price.
        if result.pushx_estimate is not None:
            result.pushx_estimate += millions_to_isk(
                settings.pushx_express_millions
            )
        if result.blackfrog_estimate is not None:
            result.blackfrog_estimate += millions_to_isk(
                settings.blackfrog_express_millions
            )
        result.expiration_days = settings.express_expiration_days
        result.days_to_complete = settings.express_days_to_complete
    _apply_discount(result, options)
    return result


def _apply_discount(result: FreightQuote, options: QuoteOptions) -> None:
    """Take the code's percentage off the final reward, after everything.

    A code that can't be used leaves the price alone and says why.
    """
    if not normalize(options.discount_code):
        return
    discount = check_code(
        options.discount_code,
        result.origin.location_id,
        result.destination.location_id,
        alliance=result.corporation is not None,
        at=options.discount_at,
    )
    discount.amount = discount_isk(result.reward, discount.percent)
    result.reward -= discount.amount
    result.discount = discount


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
    result, settings = _base_quote(
        origin_location_id,
        destination_location_id,
        m3,
        collateral,
        user,
        options.service,
    )
    return _apply_options(result, options, settings)


def standard_and_express_quotes(
    origin_location_id: int,
    destination_location_id: int,
    m3: int,
    collateral: int,
    user,
    options: QuoteOptions,
) -> tuple[FreightQuote, FreightQuote]:
    """The haul priced without and with Express, from one path search.

    ``options.express`` is ignored. The reward check compares a contract's
    reward with both to tell an Express contract by its price.
    """
    result, settings = _base_quote(
        origin_location_id,
        destination_location_id,
        m3,
        collateral,
        user,
        options.service,
    )
    express = copy.deepcopy(result)
    standard = _apply_options(
        result, replace(options, express=False), settings
    )
    express = _apply_options(express, replace(options, express=True), settings)
    return standard, express


def _base_quote(
    origin_location_id, destination_location_id, m3, collateral, user, service
):
    """The haul's price before Express and discount codes."""
    m3 = max(0, int(m3))
    collateral = max(0, int(collateral))
    origin = resolve_place(origin_location_id, user)
    destination = resolve_place(destination_location_id, user)
    if origin.solar_system_id == destination.solar_system_id:
        raise FreightQuoteError("same_system")
    settings = FreightPricingSettings.load()
    ctx = {
        "settings": settings,
        "systems": bank_systems(),
        "price": isotope_price(),
    }
    result = _cheapest(origin, destination, m3, collateral, user, service, ctx)
    _comparisons(result, ctx)
    return result, settings


def _cheapest(origin, destination, m3, collateral, user, service, ctx):
    """Freeform, or the lane's standard route when that is cheaper."""
    route = core_route_for(origin, destination, user)
    if route is None:
        return freeform_quote(
            origin, destination, m3, collateral, service=service, ctx=ctx
        )
    core = core_error = None
    try:
        core = _core_quote(
            route, origin, destination, m3, collateral, ctx, service=service
        )
    except FreightQuoteError as error:
        core_error = error
    try:
        freeform = freeform_quote(
            origin, destination, m3, collateral, service=service, ctx=ctx
        )
    except FreightQuoteError:
        if core is None:
            raise core_error  # pylint: disable=raise-missing-from
        return core
    if core is None or freeform.reward < core.reward:
        return freeform
    return core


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
    # Freeform lanes: the standard limit. Alliance logistics has no cap.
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
        pushx_estimate=pushx_estimate(path, collateral, settings),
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


def full_load_cost(
    origin_system_id: int,
    destination_system_id: int,
    *,
    systems: Optional[dict[int, FreightSystem]] = None,
    settings: Optional[FreightPricingSettings] = None,
    price: Optional[float] = None,
) -> Optional[int]:
    """Standard freeform price of a full load between two bank systems,
    before collateral, or None when there is no jump route."""
    systems = systems if systems is not None else bank_systems()
    origin = systems.get(origin_system_id)
    destination = systems.get(destination_system_id)
    if origin is None or destination is None or origin == destination:
        return None
    settings = settings or FreightPricingSettings.load()
    price = price if price is not None else isotope_price()
    try:
        path = jump_path(
            origin, destination, settings, price=price, systems=systems
        )
    except FreightQuoteError:
        return None
    _, breakdown = freeform_price(
        path, 0, 0, service=STANDARD, settings=settings, price=price
    )
    return breakdown["volume_cost"]

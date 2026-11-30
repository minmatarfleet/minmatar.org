"""Freight route reward / cost formulas."""

from __future__ import annotations

import math
from typing import Optional, Union

from freight.models import EveFreightRoute, FreightPricingSettings

# Default max volume for rate routes (UI / API exposure), and the volume
# above which a fixed route also charges its XL cargo fee.
STANDARD_MAX_M3 = 350_000


class FreightContractValidationError(ValueError):
    """Contract volume or collateral exceeds the route limits."""


def route_max_m3(route: EveFreightRoute) -> Optional[int]:
    """Effective max m³ for API/UI. Rate routes use STANDARD_MAX_M3."""
    if route.route_type == EveFreightRoute.RouteType.FIXED:
        return route.max_m3
    return STANDARD_MAX_M3


def route_max_collateral(route: EveFreightRoute) -> Optional[int]:
    """Effective max collateral for API/UI. Rate routes have no cap."""
    if route.route_type == EveFreightRoute.RouteType.FIXED:
        return route.max_collateral
    return None


def validate_route_contract(
    route: EveFreightRoute,
    m3: Union[int, float],
    collateral: int = 0,
) -> None:
    """
    Reject contracts that exceed fixed-route limits.

    Raises FreightContractValidationError with a clear message.
    """
    if route.route_type != EveFreightRoute.RouteType.FIXED:
        return

    volume = max(0, int(m3))
    coll = max(0, int(collateral))

    if route.max_m3 is not None and volume > route.max_m3:
        raise FreightContractValidationError(
            f"Volume {volume} m³ exceeds route maximum of {route.max_m3} m³."
        )
    if route.max_collateral is not None and coll > route.max_collateral:
        raise FreightContractValidationError(
            f"Collateral {coll} ISK exceeds route maximum of "
            f"{route.max_collateral} ISK."
        )


def millions_to_isk(millions: Union[int, float]) -> int:
    """Convert a fee expressed in millions of ISK to whole ISK."""
    # Rounded rather than truncated: 2.9 * 1_000_000 is 2899999.9999999995
    # in binary floating point, which would truncate to one ISK short.
    return round(float(millions) * 1_000_000)


def route_volume_rate(
    route: EveFreightRoute, *, alliance: bool = False
) -> int:
    """ISK per m³ a rate route charges this customer."""
    if alliance and route.alliance_isk_per_m3 is not None:
        return int(route.alliance_isk_per_m3)
    return int(route.isk_per_m3)


def route_collateral_fee(
    route: EveFreightRoute,
    collateral: int,
    *,
    alliance: bool = False,
    settings=None,
) -> int:
    """Collateral part of a route's reward.

    Public: ``collateral_modifier`` on all of it. Alliance, on a rate route:
    free up to the route's (or the settings') free amount, then the alliance
    modifier on the part above it.
    """
    coll = max(0, int(collateral))
    if not alliance or route.route_type == EveFreightRoute.RouteType.FIXED:
        return math.ceil(float(route.collateral_modifier) * coll)
    if settings is None:
        settings = FreightPricingSettings.load()
    free = route.alliance_free_collateral
    if free is None:
        free = settings.alliance_core_free_collateral
    modifier = route.alliance_collateral_modifier
    if modifier is None:
        modifier = settings.alliance_core_collateral_modifier
    return math.ceil(float(modifier) * max(0, coll - int(free)))


def route_cost_isk(
    route: EveFreightRoute,
    m3: Union[int, float],
    collateral: int = 0,
    *,
    alliance: bool = False,
    settings=None,
) -> int:
    """
    Courier reward for a route. Public unless ``alliance`` is set.

    Rate: ``max(min_fee, ISK/m³ * m3) + collateral fee``, using the alliance
    ISK/m³ and collateral terms for alliance customers.
    Fixed: ``fixed_fee_millions + xl_fee_millions (when volume exceeds
    STANDARD_MAX_M3) + ceil(collateral_modifier * collateral)``.
    """
    volume = max(0, int(m3))
    collateral_fee = route_collateral_fee(
        route, collateral, alliance=alliance, settings=settings
    )

    if route.route_type == EveFreightRoute.RouteType.FIXED:
        reward = millions_to_isk(route.fixed_fee_millions)
        if volume > STANDARD_MAX_M3:
            reward += millions_to_isk(route.xl_fee_millions)
        return reward + collateral_fee

    volume_cost = route_volume_rate(route, alliance=alliance) * volume
    min_fee = millions_to_isk(route.min_fee_millions or 0)
    return max(min_fee, volume_cost) + collateral_fee


def xl_fee_never_applies(route: EveFreightRoute) -> bool:
    """
    A fixed route whose XL fee can never be charged.

    The XL fee starts above STANDARD_MAX_M3, so a max volume at or below it
    stops every contract before the fee applies.
    """
    return (
        route.route_type == EveFreightRoute.RouteType.FIXED
        and float(route.xl_fee_millions or 0) > 0
        and route.max_m3 is not None
        and route.max_m3 <= STANDARD_MAX_M3
    )


# The editor's sample quote: a typical large haul, cut to the route's limits.
QUOTE_SAMPLE_M3 = 200_000
QUOTE_SAMPLE_COLLATERAL = 2_000_000_000


def sample_quote(route: EveFreightRoute) -> tuple[int, int, int]:
    """(m3, collateral, reward) for the sample haul on this route."""
    max_m3 = route_max_m3(route)
    max_collateral = route_max_collateral(route)
    m3 = QUOTE_SAMPLE_M3 if max_m3 is None else min(QUOTE_SAMPLE_M3, max_m3)
    collateral = (
        QUOTE_SAMPLE_COLLATERAL
        if max_collateral is None
        else min(QUOTE_SAMPLE_COLLATERAL, max_collateral)
    )
    return m3, collateral, route_cost_isk(route, m3, collateral)

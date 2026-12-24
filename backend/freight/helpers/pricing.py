"""Freight route reward / cost formulas."""

from __future__ import annotations

import math
from typing import Optional, Union

from freight.models import EveFreightRoute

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
    """The route's own collateral maximum, or None (no cap).

    Freight managers set it per route, for both route types.
    """
    return route.max_collateral


def contracts_needed(
    route: EveFreightRoute, m3: float, collateral: int
) -> int:
    """How many contracts a cargo takes within the route's limits."""
    contracts = 1
    for amount, most in (
        (m3, route_max_m3(route)),
        (collateral, route_max_collateral(route)),
    ):
        if most:
            contracts = max(contracts, math.ceil(amount / most))
    return contracts


def validate_route_contract(
    route: EveFreightRoute,
    m3: Union[int, float],
    collateral: int = 0,
) -> None:
    """
    Reject contracts over the route's limits: a fixed route's max volume,
    and any route's collateral maximum.

    Raises FreightContractValidationError with a clear message.
    """
    volume = max(0, int(m3))
    coll = max(0, int(collateral))
    is_fixed = route.route_type == EveFreightRoute.RouteType.FIXED

    if is_fixed and route.max_m3 is not None and volume > route.max_m3:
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


def route_collateral_fee(route: EveFreightRoute, collateral: int) -> int:
    """Collateral part of a route's reward: its modifier on all of it."""
    return math.ceil(
        float(route.collateral_modifier) * max(0, int(collateral))
    )


def route_cost_isk(
    route: EveFreightRoute,
    m3: Union[int, float],
    collateral: int = 0,
) -> int:
    """
    Courier reward for a route (standard service).

    Rate: ``max(min_fee, isk_per_m3 * m3) + ceil(collateral_modifier *
    collateral)``.
    Fixed: ``fixed_fee_millions + xl_fee_millions (when volume exceeds
    STANDARD_MAX_M3) + ceil(collateral_modifier * collateral)``.
    """
    volume = max(0, int(m3))
    collateral_fee = route_collateral_fee(route, collateral)

    if route.route_type == EveFreightRoute.RouteType.FIXED:
        reward = millions_to_isk(route.fixed_fee_millions)
        if volume > STANDARD_MAX_M3:
            reward += millions_to_isk(route.xl_fee_millions)
        return reward + collateral_fee

    volume_cost = int(route.isk_per_m3) * volume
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

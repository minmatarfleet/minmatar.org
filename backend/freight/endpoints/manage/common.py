"""Shared schemas and checks for the freight route editor.

Access is the ``freight.manage`` feature: chief of the Freighters
group or of its tribe. The legacy permission
``freight.change_evefreightroute`` still grants it.
"""

from typing import Optional

from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from freight.helpers.pricing import sample_quote, xl_fee_never_applies
from freight.models import EveFreightRoute
from groups.helpers.feature_access import can_use_feature

FEATURE = "freight.manage"

# An empty editor box sends null. These are the only fields that should clear.
NULLABLE_FIELDS = frozenset(
    {
        "max_m3",
        "max_collateral",
        "alliance_isk_per_m3",
    }
)

FIELDS = (
    "route_type",
    "isk_per_m3",
    "alliance_isk_per_m3",
    "collateral_modifier",
    "fixed_fee_millions",
    "xl_fee_millions",
    "max_m3",
    "max_collateral",
    "expiration_days",
    "days_to_complete",
    "active",
    "shadow_contracts",
    "is_core",
    "min_fee_millions",
)


def can_manage(user) -> bool:
    return can_use_feature(user, FEATURE)


def forbidden():
    return 403, ErrorResponse.new("Freight route permission required")


class RouteLocation(BaseModel):
    location_id: int
    name: str
    short_name: str
    solar_system_id: Optional[int] = None
    solar_system_name: str = ""
    security: Optional[float] = None


class RouteQuote(BaseModel):
    """What a sample haul costs on a route, and whether its XL fee is dead."""

    m3: int
    collateral: int
    cost: int
    fee_never_applies: bool


class ManageRoute(BaseModel):
    route_id: int
    origin: Optional[RouteLocation]
    destination: Optional[RouteLocation]
    route_type: str
    isk_per_m3: int
    alliance_isk_per_m3: Optional[int] = None
    collateral_modifier: float
    fixed_fee_millions: float
    xl_fee_millions: float
    max_m3: Optional[int]
    max_collateral: Optional[int]
    expiration_days: int
    days_to_complete: int
    active: bool
    shadow_contracts: bool
    is_core: bool = True
    min_fee_millions: float = 0
    # Fixed route with an XL fee that its max volume never reaches.
    fee_never_applies: bool = False
    quote: Optional[RouteQuote] = None
    # Standard freeform price of a full load on the same lane, before
    # collateral: above this volume freeform is cheaper than the route.
    freeform_full_load: Optional[int] = None


class ManageRoutes(BaseModel):
    routes: list[ManageRoute]
    locations: list[RouteLocation]


class RouteCreateRequest(BaseModel):
    origin_location_id: int
    destination_location_id: int
    # Also add the reverse route with the same prices, unless it exists.
    add_return: bool = False
    route_type: str = "rate"
    isk_per_m3: int = Field(default=0, ge=0)
    alliance_isk_per_m3: Optional[int] = Field(default=None, ge=0)
    collateral_modifier: float = Field(default=0, ge=0)
    fixed_fee_millions: float = Field(default=0, ge=0)
    xl_fee_millions: float = Field(default=0, ge=0)
    # Left out, the first four start at the service settings' defaults.
    max_m3: Optional[int] = Field(default=None, ge=0)
    max_collateral: Optional[int] = Field(default=None, ge=0)
    expiration_days: Optional[int] = Field(default=None, ge=1)
    days_to_complete: Optional[int] = Field(default=None, ge=1)
    active: bool = True
    shadow_contracts: bool = False
    is_core: bool = True
    min_fee_millions: float = Field(default=0, ge=0)


class RouteQuoteRequest(BaseModel):
    """Unsaved editor values, priced as the route would price them."""

    route_type: str = "rate"
    isk_per_m3: int = Field(default=0, ge=0)
    collateral_modifier: float = Field(default=0, ge=0)
    fixed_fee_millions: float = Field(default=0, ge=0)
    xl_fee_millions: float = Field(default=0, ge=0)
    max_m3: Optional[int] = Field(default=None, ge=0)
    max_collateral: Optional[int] = Field(default=None, ge=0)
    min_fee_millions: float = Field(default=0, ge=0)


class RoutePatchRequest(BaseModel):
    route_type: Optional[str] = None
    isk_per_m3: Optional[int] = Field(default=None, ge=0)
    alliance_isk_per_m3: Optional[int] = Field(default=None, ge=0)
    collateral_modifier: Optional[float] = Field(default=None, ge=0)
    fixed_fee_millions: Optional[float] = Field(default=None, ge=0)
    xl_fee_millions: Optional[float] = Field(default=None, ge=0)
    max_m3: Optional[int] = Field(default=None, ge=0)
    max_collateral: Optional[int] = Field(default=None, ge=0)
    expiration_days: Optional[int] = Field(default=None, ge=1)
    days_to_complete: Optional[int] = Field(default=None, ge=1)
    active: Optional[bool] = None
    shadow_contracts: Optional[bool] = None
    is_core: Optional[bool] = None
    min_fee_millions: Optional[float] = Field(default=None, ge=0)


def _location(location, security=None) -> Optional[RouteLocation]:
    if location is None:
        return None
    return RouteLocation(
        location_id=location.location_id,
        name=location.location_name,
        short_name=location.short_name,
        solar_system_id=location.solar_system_id,
        solar_system_name=location.solar_system_name,
        security=(security or {}).get(location.solar_system_id),
    )


def quote_schema(route: EveFreightRoute) -> RouteQuote:
    m3, collateral, cost = sample_quote(route)
    return RouteQuote(
        m3=m3,
        collateral=collateral,
        cost=cost,
        fee_never_applies=xl_fee_never_applies(route),
    )


def route_schema(
    route: EveFreightRoute,
    *,
    security: Optional[dict] = None,
    freeform_full_load: Optional[int] = None,
) -> ManageRoute:
    return ManageRoute(
        route_id=route.id,
        origin=_location(route.origin_location, security),
        destination=_location(route.destination_location, security),
        route_type=route.route_type,
        isk_per_m3=route.isk_per_m3,
        alliance_isk_per_m3=route.alliance_isk_per_m3,
        collateral_modifier=route.collateral_modifier,
        fixed_fee_millions=route.fixed_fee_millions,
        xl_fee_millions=route.xl_fee_millions,
        max_m3=route.max_m3,
        max_collateral=route.max_collateral,
        expiration_days=route.expiration_days,
        days_to_complete=route.days_to_complete,
        active=route.active,
        shadow_contracts=route.shadow_contracts,
        is_core=route.is_core,
        min_fee_millions=route.min_fee_millions,
        fee_never_applies=xl_fee_never_applies(route),
        quote=quote_schema(route),
        freeform_full_load=freeform_full_load,
    )

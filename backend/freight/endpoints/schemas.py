from datetime import date
from typing import Optional

from pydantic import BaseModel


class FreightContractResponse(BaseModel):
    """Single freight contract for list/views.

    Reward and collateral are null for anyone who can't see every contract.
    So are the other details a History row opens to (the route, the delivery
    date and the quote check) on finished contracts.
    """

    # standard | corporation | express | urgent: what the list colours by.
    kind: str = "standard"
    contract_id: int
    status: str
    start_location_name: Optional[str] = None
    end_location_name: Optional[str] = None
    volume: int
    collateral: Optional[int] = None
    reward: Optional[int] = None
    date_issued: str
    date_completed: Optional[str] = None
    # When an outstanding contract can no longer be accepted.
    date_expired: Optional[str] = None
    issuer_id: Optional[int] = None
    # The issuer's site character (primary), null when not on the site.
    issuer_character_name: Optional[str] = None
    # The issuer's EVE character name, stored when contracts sync. Null
    # until it has been looked up, or when ESI has none.
    issuer_name: Optional[str] = None
    completed_by_id: Optional[int] = None
    completed_by_character_name: Optional[str] = None
    updated_at: Optional[str] = None
    # Reward vs the calculator's quote when first seen: correct |
    # underpaid | above | unchecked. Null for viewers who may not see it.
    reward_check: Optional[str] = None
    # The quote it was checked against (null: no quote, or hidden).
    expected_reward: Optional[int] = None


class FreightContractHistoryResponse(BaseModel):
    """One page of finished contracts, newest delivery first."""

    items: list[FreightContractResponse]
    # Every contract the search matches, not just this page.
    total: int
    limit: int
    offset: int


class FreightCharacterStatResponse(BaseModel):
    """Character stats: primary character and completed contract count (e.g. last 30 days)."""

    primary_character_id: Optional[int] = None
    primary_character_name: Optional[str] = None
    completed_contracts_count: int


class FreightContractsStatsResponse(BaseModel):
    """Aggregate metrics for the freight contracts list header."""

    active_count: int
    average_delivery_seconds: Optional[int] = None
    active_haulers_count: int
    window_days: int = 30


class FreightSystemResponse(BaseModel):
    """A system in the delivery bank."""

    solar_system_id: int
    name: str
    security: Optional[float] = None
    region_name: str
    is_hub: bool
    is_highsec: bool


class FreightDestinationResponse(BaseModel):
    """A station or structure a contract can start or end at."""

    location_id: int
    name: str
    is_structure: bool
    station_type_id: Optional[int] = None
    station_type_name: str
    blocked: bool
    blocked_reason: Optional[str] = None


class FreightDestinationsResponse(BaseModel):
    solar_system_id: int
    served: bool
    destinations: list[FreightDestinationResponse]


class FreightQuotePlace(BaseModel):
    location_id: int
    name: str
    solar_system_id: int
    solar_system_name: str


class FreightPopularRouteResponse(BaseModel):
    """A route the calculator offers as one click: both ends filled in."""

    origin: FreightQuotePlace
    destination: FreightQuotePlace


class FreightQuoteLeg(BaseModel):
    from_system_id: int
    from_system_name: str
    to_system_id: int
    to_system_name: str
    security: Optional[float] = None
    ly: float


class FreightQuoteBreakdown(BaseModel):
    fuel_out: int = 0
    fuel_back: int = 0
    cynos: int = 0
    highsec: int = 0
    hauler_pay: int = 0
    volume_cost: int = 0
    # A standard route's smallest reward before collateral (0: none).
    min_fee: int = 0
    express: int = 0
    collateral: int = 0


class FreightQuoteCorporation(BaseModel):
    corporation_id: int
    name: str
    ticker: str


class FreightQuoteOptionsResponse(BaseModel):
    """What a pilot can pick beside the haul."""

    corporations: list[FreightQuoteCorporation]
    can_mark_urgent: bool
    express_fee: int
    express_expiration_days: int
    express_days_to_complete: int
    # The chiefs' disclaimer for the calculator; blank when there is none.
    quote_disclaimer: str = ""


class FreightQuoteDiscount(BaseModel):
    """What the typed discount code does to this haul."""

    code: str
    # unknown | alliance | disabled | expired | wrong_route | rate_limited;
    # "" applied.
    error: str = ""
    percent: int = 0
    # ISK taken off the reward.
    amount: int = 0
    # When it applies, or when it expired.
    last_day: Optional[date] = None


class FreightQuoteResponse(BaseModel):
    """A priced haul: the cheaper of the lane's standard route and
    freeform, for standard service or alliance logistics (corporation)."""

    kind: str
    service: str
    corporation: Optional[FreightQuoteCorporation] = None
    express: bool = False
    urgent: bool = False
    contract_title: str = ""
    # Null when no code was typed. ``reward`` is already after it.
    discount: Optional[FreightQuoteDiscount] = None
    route_id: Optional[int] = None
    origin: FreightQuotePlace
    destination: FreightQuotePlace
    m3: int
    collateral: int
    reward: int
    isk_per_m3: int
    total_ly: float
    cynos: int
    highsec_gates: int
    path: list[FreightQuoteLeg]
    breakdown: FreightQuoteBreakdown
    pushx_estimate: Optional[int] = None
    savings_pct: Optional[float] = None
    blackfrog_estimate: Optional[int] = None
    # Whether checkout shows the saved-vs rows at all.
    show_savings: bool = True
    # For the Fuel line's breakdown.
    isotope_price: float = 0
    fuel_per_ly: float = 0
    return_ly: float = 0
    max_m3: Optional[int] = None
    max_collateral: Optional[int] = None
    expiration_days: int
    days_to_complete: int


class FreightQuoteErrorResponse(BaseModel):
    code: str
    detail: str


class FreightStandardRoute(BaseModel):
    """A standard route a pilot can pick to fill From and To."""

    route_id: int
    origin: FreightQuotePlace
    destination: FreightQuotePlace
    isk_per_m3: int
    # from: leaves the pilot's From system; into: reaches their To system.
    group: str

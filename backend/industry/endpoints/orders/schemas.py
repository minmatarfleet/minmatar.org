"""Shared request/response schemas for order endpoints."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal

from pydantic import BaseModel, Field


class OrderLocationResponse(BaseModel):
    """Location where the order should be built/delivered."""

    location_id: int
    location_name: str
    short_name: str = ""
    solar_system_name: str = ""
    staging: bool = False
    deployment: bool = False
    # False when the location has no facility profile to plan profit with.
    costed: bool = True
    # Who can dock; empty means anyone in the alliance.
    dock_tickers: List[str] = []


class OrderItemQuantityResponse(BaseModel):
    """One item in an order with quantity (flat list entry)."""

    eve_type_id: int
    eve_type_name: str
    quantity: int
    target_unit_price: Decimal | None = None
    estimated_profit_per_unit: int | None = None
    # True when the builder also delivers each hull fitted (#3557).
    fitting_included: bool = False


class OrderFittingResponse(BaseModel):
    """The fitting the builder delivers with each hull of a line."""

    fit_name: str
    eft: str
    # Everything in the fitting, hull not counted, per hull.
    volume_m3: float


class OrderAssigneeResponse(BaseModel):
    """A character assigned to build something on this order (flat list entry)."""

    character_id: int
    character_name: str


class OrderListItemResponse(BaseModel):
    """One order in the list with location, flat items and assignees."""

    id: int
    created_at: datetime
    needed_by: date
    fulfilled_at: datetime | None
    public_short_code: str
    contract_to: str
    character_id: int | None = None
    character_name: str = ""
    location: OrderLocationResponse | None
    items: List[OrderItemQuantityResponse]
    assigned_to: List[OrderAssigneeResponse]


class AssignmentResponse(BaseModel):
    """A character committed to build part of an order item."""

    id: int
    character_id: int
    character_name: str
    quantity: int
    target_unit_price: Decimal | None = None
    delivered_quantity: int = 0
    delivered_at: datetime | None = None
    has_blueprints: bool = False


class OrderItemResponse(BaseModel):
    """One line item with its assignments."""

    id: int
    eve_type_id: int
    eve_type_name: str
    quantity: int
    unassigned_quantity: int
    self_assign_maximum: int | None = None
    self_assign_window_ends_at: datetime
    target_unit_price: Decimal | None = None
    estimated_profit_per_unit: int | None = None
    assignments: List[AssignmentResponse]
    # Set when "Fitting included" is ticked on the line; None otherwise.
    fitting: OrderFittingResponse | None = None


class BlueprintCoordinatorEveTypeResponse(BaseModel):
    """One type a coordinator covers (ship, mineral, or PI)."""

    eve_type_id: int
    eve_type_name: str


class BlueprintCoordinatorResponse(BaseModel):
    """Volunteer who can supply selected types on an order."""

    id: int
    character_id: int
    character_name: str
    eve_types: List[BlueprintCoordinatorEveTypeResponse]


# Same shape for mineral / PI coordinators (shared response schema).
MineralCoordinatorResponse = BlueprintCoordinatorResponse
PiCoordinatorResponse = BlueprintCoordinatorResponse
CoordinatorEveTypeResponse = BlueprintCoordinatorEveTypeResponse


class OrderDetailResponse(BaseModel):
    """Full order with items and who committed to each item."""

    id: int
    created_at: datetime
    needed_by: date
    fulfilled_at: datetime | None
    public_short_code: str
    contract_to: str
    character_id: int | None = None
    character_name: str = ""
    campaign_slug: str | None = None
    campaign_id: int | None = None
    location: OrderLocationResponse | None
    items: List[OrderItemResponse]
    blueprint_coordinators: List[BlueprintCoordinatorResponse] = []
    mineral_coordinators: List[MineralCoordinatorResponse] = []
    pi_coordinators: List[PiCoordinatorResponse] = []
    mineral_options: List[CoordinatorEveTypeResponse] = []
    pi_options: List[CoordinatorEveTypeResponse] = []
    profit_breakdown_computed_at: datetime | None = None
    can_refresh_profit_breakdown: bool = False


# Request schemas for POST /orders
class OrderItemInput(BaseModel):
    """One line item: eve type and quantity."""

    eve_type_id: int
    quantity: int
    self_assign_maximum: int | None = None
    # Sets the line's ask price. Never below the build cost for the
    # quantity; a preset under it falls back to the build cost.
    price_basis: (
        Literal["jita_buy", "jita_split", "jita_sell", "margin"] | None
    ) = None
    margin_percent: float | None = None
    # "Fitting included" (#3557): the EFT block the builder fits each hull
    # with. Its hull must be eve_type_id. Leave out for a plain line.
    fit_eft: str | None = Field(default=None, max_length=20_000)


class CreateOrderRequest(BaseModel):
    """Request body for creating an industry order."""

    needed_by: date
    character_id: int | None = None
    location_id: int | None = None
    contract_to: str = ""
    campaign_id: int | None = None
    items: List[OrderItemInput]
    # Optional. The order form sends a hash of the order and the minute it
    # was submitted: a second create with the same key from the same user
    # returns the first order (200) instead of making another.
    idempotency_key: str | None = Field(default=None, max_length=64)


class OrderLinePricingResponse(BaseModel):
    """Build-cost floor and Jita prices for one order line (per unit)."""

    type_id: int
    quantity: int
    build_cost_per_unit: int
    jita_buy: int | None
    jita_split: int | None
    jita_sell: int | None
    ship_in_per_unit: int
    jita_delivered: int | None


class CreateOrderResponse(BaseModel):
    """Response after creating an order."""

    order_id: int
    public_short_code: str


class OrderCapabilitiesResponse(BaseModel):
    """Whether the current user may submit manufacturing orders."""

    can_submit: bool
    produced_only: bool


class PostOrderItemAssignmentRequest(BaseModel):
    """Assign quantity of a line to one of the user's characters."""

    character_id: int
    quantity: int
    has_blueprints: bool = False


class PatchOrderItemAssignmentRequest(BaseModel):
    """Mark assignment delivery state.

    Optional ``quantity`` is the size of this delivery batch. When omitted with
    ``delivered=true``, remaining undelivered units are marked delivered
    (backward compatible full delivery).
    """

    delivered: bool
    quantity: int | None = None


class BlueprintCoordinatorWriteRequest(BaseModel):
    """Create or update a coordinator's covered types."""

    character_id: int
    eve_type_ids: List[int]


class PatchBlueprintCoordinatorRequest(BaseModel):
    """Replace the types a coordinator covers."""

    eve_type_ids: List[int]


# Aliases for mineral / PI write bodies (identical shape).
MineralCoordinatorWriteRequest = BlueprintCoordinatorWriteRequest
PatchMineralCoordinatorRequest = PatchBlueprintCoordinatorRequest
PiCoordinatorWriteRequest = BlueprintCoordinatorWriteRequest
PatchPiCoordinatorRequest = PatchBlueprintCoordinatorRequest


class ProfitSummaryOrderResponse(BaseModel):
    """One order candidate for the profit-summary filter UI."""

    id: int
    public_short_code: str
    needed_by: date
    location_label: str
    fulfilled_at: date | None
    item_count: int
    item_type_ids: List[int]
    included: bool


class ProfitSummaryRowResponse(BaseModel):
    """Aggregated product line with Amamake cost vs order ask (or Jita fallback)."""

    name: str
    type_id: int
    kind: str
    qty: int
    isk_per_lp: float | None
    cost_per: int
    unit_price: int
    price_source: str
    profit_per: int
    order_profit: int
    note: str | None = None


class ProfitSummaryTotalsResponse(BaseModel):
    total_order_amount: int
    total_profit: int
    line_count: int
    total_qty: int
    best_name: str | None
    best_profit: int | None
    worst_name: str | None
    worst_profit: int | None


class OrdersProfitSummaryResponse(BaseModel):
    """Canvas-style profit rollup for filtered industry orders."""

    orders: List[ProfitSummaryOrderResponse]
    rows: List[ProfitSummaryRowResponse]
    totals: ProfitSummaryTotalsResponse
    assumptions: List[str]
    facility_key: str
    compressed: bool
    # Included orders with no stored profit breakdown yet (still computing).
    pending_count: int = 0


class OrderProfitBreakdownResponse(BaseModel):
    """Stored per-order profit/price breakdown snapshot."""

    rows: List[ProfitSummaryRowResponse]
    totals: ProfitSummaryTotalsResponse
    assumptions: List[str]
    facility_key: str
    compressed: bool


class OrderMaterialNeedResponse(BaseModel):
    """A mineral or PI material: what the order needs, what buyback has."""

    eve_type_id: int
    eve_type_name: str
    needed: int
    in_buyback: int


class OrderFittingsAccessResponse(BaseModel):
    """Whether the viewer has anything on the order's Fittings tab."""

    available: bool


class OrderFittingChoice(BaseModel):
    """A fit for a ship on the Fittings tab."""

    # None for the fit the order's line asks for.
    fitting_id: int | None = None
    name: str
    # The fitting's Jita price for one ship, hull not counted. None while a
    # part has no price.
    isk: int | None = None


class OrderFittingShip(BaseModel):
    """A ship the viewer has to fit."""

    item_id: int
    eve_type_id: int
    eve_type_name: str
    # Ships the viewer claimed and hasn't delivered, or the whole line.
    quantity: int
    # True for a builder: the line says which fit, and they deliver it fitted.
    fitting_included: bool
    fits: List[OrderFittingChoice]


class OrderPurchaseListShip(BaseModel):
    eve_type_id: int
    eve_type_name: str
    quantity: int


class OrderPurchaseList(BaseModel):
    """A fitting order the viewer made on this tab."""

    id: int
    status: str
    guide_step: str
    ships: List[OrderPurchaseListShip]


class OrderFittingsResponse(BaseModel):
    """The Fittings tab: ships still to fit, and purchase lists made."""

    # Empty for a viewer who may not see the place.
    location_name: str = ""
    ships: List[OrderFittingShip]
    purchase_lists: List[OrderPurchaseList]


class OrderFittingsLineRequest(BaseModel):
    item_id: int
    quantity: int
    # For a line without a fitting: the fit its owner picked.
    fitting_id: int | None = None


class OrderFittingsRequest(BaseModel):
    lines: List[OrderFittingsLineRequest]


class OrderFittingsCreatedResponse(BaseModel):
    id: int


class OrderSupplyResponse(BaseModel):
    """Minerals and PI to build every ship on an order."""

    minerals: List[OrderMaterialNeedResponse]
    pi: List[OrderMaterialNeedResponse]
    # Ships whose build could not be worked out, so the list is short.
    missing: List[str] = []


class OrderLpOfferResponse(BaseModel):
    """LP a pilot says they can put in. The pilots settle the rest."""

    id: int
    character_id: int
    character_name: str
    quantity: int


class OrderLpShipResponse(BaseModel):
    eve_type_id: int
    eve_type_name: str
    quantity: int


class OrderLpNeedResponse(BaseModel):
    """One LP currency an order's navy blueprints cost, and its offers."""

    corporation_id: int
    corporation_name: str
    needed: int
    offered: int
    ships: List[OrderLpShipResponse]
    offers: List[OrderLpOfferResponse]


class OrderLpOfferRequest(BaseModel):
    character_id: int
    corporation_id: int
    quantity: int


class OrderMaterialOptionsResponse(BaseModel):
    """Mineral and PI types available for coordinator signup on an order."""

    mineral_options: List[CoordinatorEveTypeResponse]
    pi_options: List[CoordinatorEveTypeResponse]


class IndustryOrderCharacterStatResponse(BaseModel):
    """Manufacturer stats: primary character and delivered ISK estimate (last 30 days)."""

    primary_character_id: int | None = None
    primary_character_name: str | None = None
    delivered_isk_estimate: Decimal


class BuildPackResponse(BaseModel):
    """One outstanding BUILD alliance pack contract (identical rows collapsed)."""

    title: str
    count: int
    price: Decimal | None = None
    location_name: str | None = None


class OrderClaimCharacterResponse(BaseModel):
    character_id: int
    character_name: str
    is_primary: bool = False


class OrderClaimCharactersResponse(BaseModel):
    """The user's characters that can dock at the order's delivery location."""

    restricted: bool
    location_name: str = ""
    dock_tickers: List[str] = []
    characters: List[OrderClaimCharacterResponse] = []

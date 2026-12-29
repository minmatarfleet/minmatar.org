from typing import List, Optional

from pydantic import BaseModel, Field

from app.limits import MAX_PASTE_CHARS


class BuybackLocationResponse(BaseModel):
    location_id: int
    name: str
    short_name: str
    # The structure or station type, for its icon. Null when nobody recorded it.
    type_id: Optional[int] = None


class BuybackRateRules(BaseModel):
    ore_refine: float = Field(default=0.85, ge=0, le=1)
    demand_jita_buy: float = Field(default=1.0, ge=0, le=1)
    surplus_jita_buy: float = Field(default=0.9, ge=0, le=1)


class BuybackAppraiseRequest(BaseModel):
    paste: str = Field(..., min_length=1, max_length=MAX_PASTE_CHARS)


class BuybackAppraisalLine(BaseModel):
    type_id: Optional[int] = None
    name: str
    quantity: int
    category: str
    rate: Optional[float] = None
    jita_buy: Optional[float] = None
    unit_price: Optional[float] = None
    line_total: Optional[float] = None
    accepted: bool
    reject_reason: Optional[str] = None
    rate_reason: Optional[str] = None
    price_jump: Optional[float] = Field(
        default=None,
        description=(
            "How far the Jita price is above usual (0.35 is 35%), when that "
            "is why the item is refused for now."
        ),
    )


class BuybackAppraisalResponse(BaseModel):
    lines: List[BuybackAppraisalLine]
    offer_total: float
    accepted_count: int
    rejected_count: int
    rate_rules: BuybackRateRules


class BuybackDemandProduct(BaseModel):
    type_id: int
    name: str
    # How many were ordered in the last 90 days.
    quantity: int
    is_ship: bool


class BuybackAcceptedItemResponse(BaseModel):
    type_id: int
    name: str
    category: str
    in_demand: bool = False
    demand_status: str = "surplus"
    demand_quantity: int = 0
    # The orders that put it in demand, most ordered first.
    demand_products: List[BuybackDemandProduct] = []
    stockpile_quantity: int = 0


class BuybackSettingsResponse(BaseModel):
    active: bool
    assignee_name: str
    corporation_id: int
    location: Optional[BuybackLocationResponse] = None
    # Main location first, then the other accepted contract locations.
    locations: List[BuybackLocationResponse] = []
    accepted_categories: List[str]
    accepted_items: List[BuybackAcceptedItemResponse] = []
    rate_rules: BuybackRateRules
    exclusions: List[str]
    discord_thread_url: str
    leading_text: str


class BuybackOnHandItem(BaseModel):
    type_id: int
    name: str
    category: Optional[str] = None
    quantity: int
    demand_status: Optional[str] = None
    isk_value: Optional[float] = None


class BuybackOnHandResponse(BaseModel):
    items: List[BuybackOnHandItem]
    updated_at: Optional[str] = None


class BuybackStockStatsResponse(BaseModel):
    stockpile_value: int
    reserved_value: int = 0
    remaining_isk: Optional[int] = None
    turnover_value: int
    window_days: int = 30


class BuybackLedgerEntryResponse(BaseModel):
    id: int
    reason: str
    type_id: int
    name: str
    quantity: int
    occurred_at: str
    unit_price: Optional[float] = None
    isk_total: Optional[float] = None
    isk_value: Optional[float] = None
    source_id: str
    location_id: Optional[int] = None
    counterparty_id: Optional[int] = None
    counterparty_name: Optional[str] = None
    counterparty_kind: Optional[str] = None


class BuybackLedgerResponse(BaseModel):
    entries: List[BuybackLedgerEntryResponse]
    count: int


class BuybackContractResponse(BaseModel):
    contract_id: int
    status: str
    location_name: str
    volume: int
    price: int
    title: str
    date_issued: str
    date_completed: Optional[str] = None
    issuer_id: Optional[int] = None
    issuer_character_name: Optional[str] = None
    acceptor_id: Optional[int] = None
    acceptor_character_name: Optional[str] = None
    updated_at: Optional[str] = None


class BuybackContractsStatsResponse(BaseModel):
    outstanding_count: int
    outstanding_isk: int
    finished_count: int
    finished_isk: int
    average_processing_seconds: Optional[int] = None
    window_days: int = 30


class BuybackPurchaseFillRequest(BaseModel):
    paste: str = Field(..., min_length=1, max_length=MAX_PASTE_CHARS)
    source: Optional[str] = None
    character_id: Optional[int] = None
    facility_key: Optional[str] = None
    use_reprocessing_implants: bool = False


class BuybackPurchasePick(BaseModel):
    type_id: int
    name: str
    quantity: int
    fill_source: str
    unit_price: Optional[float] = None
    line_total: Optional[float] = None


class BuybackPurchaseShortfall(BaseModel):
    type_id: Optional[int] = None
    name: str
    quantity: int


class BuybackPurchaseFillResponse(BaseModel):
    picks: List[BuybackPurchasePick]
    shortfalls: List[BuybackPurchaseShortfall]
    unresolved_names: List[str]
    janice_tsv: str
    shortfall_tsv: str
    contract_total: int
    refine_rate: float
    refine_rate_source: str = ""
    facility_key: str = ""
    facility_name: str = ""
    sell_price_basis: str
    sell_markup: float


class BuybackPurchaseOrderLineResponse(BaseModel):
    type_id: int
    name: str
    quantity: int
    unit_price: float
    line_total: float
    fill_source: str


class BuybackPurchaseOrderResponse(BaseModel):
    id: int
    status: str
    source: str
    created_by_user_id: int
    character_id: Optional[int] = None
    character_name: str
    contract_total: int
    sell_price_basis: str
    sell_markup: float
    janice_tsv: str
    created_at: str
    completed_at: Optional[str] = None
    discord_thread_id: Optional[int] = None
    discord_thread_url: Optional[str] = None
    lines: List[BuybackPurchaseOrderLineResponse]


class BuybackPurchaseDiscordAckRequest(BaseModel):
    discord_user_id: int
    action: str


class BuybackPurchaseOrderListResponse(BaseModel):
    orders: List[BuybackPurchaseOrderResponse]
    count: int


class BuybackPurchaseCapabilitiesResponse(BaseModel):
    can_manage: bool


class BuybackHistoryRowResponse(BaseModel):
    kind: str = Field(..., description="sell or buy, from the pilot's side")
    source: str = Field(..., description="contract, order or market")
    id: int
    status: str
    created_at: str
    pilot_id: Optional[int] = None
    pilot_name: str = ""
    pilot_is_corporation: bool = False
    location_name: str = ""
    volume: int
    price: int
    accepted_by_id: Optional[int] = None
    accepted_by_name: str = ""
    # Only on the viewer's own purchases, or for the buyback team.
    order: Optional[BuybackPurchaseOrderResponse] = None


class BuybackHistoryStatsResponse(BaseModel):
    outstanding_count: int
    finished_count: int
    average_processing_seconds: Optional[int] = None
    updated_at: Optional[str] = None
    window_days: int = 30


class BuybackHistoryResponse(BaseModel):
    outstanding: List[BuybackHistoryRowResponse]
    finished: List[BuybackHistoryRowResponse]
    finished_total: int
    limit: int
    offset: int
    stats: BuybackHistoryStatsResponse
    can_manage: bool = False
    own_only: bool = False
    linked_order: Optional[BuybackHistoryRowResponse] = None
    linked_order_missing: bool = False

"""Schemas for industry loyalty / LP buyback endpoints."""

from datetime import date, datetime
from typing import Literal, Optional

from ninja import Schema


class LoyaltyVolumeDiscount(Schema):
    """What buyers pay per LP on an order of at least ``from_lp``."""

    from_lp: int
    isk_per_lp: int


class LoyaltyCurrencyResponse(Schema):
    id: int
    name: str
    corporation_id: int
    default_isk_per_lp: int
    express_isk_per_lp: Optional[int] = None
    is_active: bool
    allow_buy: bool = True
    allow_sell: bool = True
    conversion_fee_percent: int = 0
    # What buyers pay us per LP; null when we don't sell this LP.
    sell_isk_per_lp: Optional[int] = None
    # Smallest amount first.
    volume_discounts: list[LoyaltyVolumeDiscount] = []


class LoyaltyCapabilitiesResponse(Schema):
    can_manage: bool
    can_trade: bool


class LoyaltyMarketOrderClaimResponse(Schema):
    id: int
    amount: int
    destination_character_name: str = ""
    destination_corporation_name: str = ""
    destination_corporation_id: Optional[int] = None
    claimed_by_user_id: Optional[int] = None
    claimed_by_name: Optional[str] = None
    claimed_by_character_id: Optional[int] = None
    created_at: datetime


class LoyaltyMarketOrderResponse(Schema):
    id: int
    loyalty_point_id: int
    loyalty_point_name: str
    corporation_id: int
    side: str
    quantity: int
    quantity_claimed: int = 0
    quantity_remaining: int = 0
    isk_per_lp: int
    tier: str = "standard"
    express_due_at: Optional[datetime] = None
    status: str
    created_by_user_id: Optional[int] = None
    created_by_name: Optional[str] = None
    created_by_character_id: Optional[int] = None
    # The character a sell order's LP comes from, when the seller said.
    seller_character_id: Optional[int] = None
    seller_character_name: str = ""
    # Or the corporation whose LP wallet it comes from.
    seller_corporation_id: Optional[int] = None
    seller_corporation_name: str = ""
    claimed_by_user_id: Optional[int] = None
    claimed_by_name: Optional[str] = None
    claimed_by_character_id: Optional[int] = None
    destination_character_name: str = ""
    destination_corporation_id: Optional[int] = None
    discord_thread_id: Optional[int] = None
    # Only GET /orders/{id} fills this (one channel lookup per order).
    discord_thread_url: str = ""
    notes: str = ""
    claims: list[LoyaltyMarketOrderClaimResponse] = []
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class LoyaltyMarketOrdersListResponse(Schema):
    items: list[LoyaltyMarketOrderResponse]
    total: int
    limit: Optional[int] = None
    offset: int = 0


class CreateLoyaltyMarketOrderRequest(Schema):
    loyalty_point_id: int
    side: str
    quantity: int
    isk_per_lp: Optional[int] = None
    tier: str = "standard"
    destination_character_name: str = ""
    notes: str = ""
    seller_character_id: Optional[int] = None
    # Instead of a character: one their characters are in (GET /sell-options).
    seller_corporation_id: Optional[int] = None
    # The price the seller saw; refused when it changed since.
    expected_isk_per_lp: Optional[int] = None


class ClaimLoyaltyMarketOrderRequest(Schema):
    amount: Optional[int] = None
    destination_character_name: str = ""
    destination_corporation_name: str = ""


class PatchLoyaltyMarketOrderRequest(Schema):
    status: Optional[str] = None
    destination_character_name: Optional[str] = None
    notes: Optional[str] = None


class DiscordAckLoyaltyMarketOrderRequest(Schema):
    discord_user_id: int
    action: str


class LoyaltyOrderStatsTier(Schema):
    orders: int
    completed: int
    avg_close_seconds: Optional[int] = None
    median_close_seconds: Optional[int] = None
    paid_within_day: int = 0
    lp_completed: int = 0
    isk_completed: int = 0
    avg_isk_per_lp: Optional[float] = None


class LoyaltyOrderStatsWeek(Schema):
    week_start: date
    lp: int


class LoyaltyOrderStatsConverter(Schema):
    user_id: int
    name: str
    character_id: Optional[int] = None
    orders: int
    lp: int
    isk: int
    median_settle_seconds: Optional[int] = None


class LoyaltyOrderStatsResponse(LoyaltyOrderStatsTier):
    days: int
    median_claim_seconds: Optional[int] = None
    median_settle_seconds: Optional[int] = None
    standard: LoyaltyOrderStatsTier
    express: LoyaltyOrderStatsTier
    weekly: list[LoyaltyOrderStatsWeek] = []
    converters: list[LoyaltyOrderStatsConverter] = []


class LoyaltyLedgerEntryResponse(Schema):
    id: int
    account_id: int
    account_name: str
    account_role: str
    loyalty_point_id: int
    loyalty_point_name: str
    corporation_id: int
    amount: int
    isk_per_lp: int
    balance_after: int
    notes: str = ""
    market_order_id: Optional[int] = None
    seller_user_id: Optional[int] = None
    seller_character_name: str = ""
    counterparty_user_id: Optional[int] = None
    counterparty_character_name: str = ""
    created_by_user_id: Optional[int] = None
    created_by_name: Optional[str] = None
    created_at: datetime


class LoyaltyOfferConversionCosts(Schema):
    """Per-LP costs inside one side's net conversion (plan_costing defaults)."""

    sales_tax_isk_per_lp: Optional[float] = None
    input_freight_isk_per_lp: Optional[float] = None
    output_freight_isk_per_lp: Optional[float] = None


class LoyaltyOfferRequiredItem(Schema):
    """One item the store asks for, per trade."""

    type_id: int
    name: str
    quantity: int


class LoyaltyOfferResponse(Schema):
    offer_id: int
    corporation_id: int
    type_id: int
    type_name: str
    currency_name: str
    lp_cost: int
    isk_cost: int
    ak_cost: int
    quantity: int
    required_items_summary: str
    required_items: list[LoyaltyOfferRequiredItem] = []
    other_cost: Optional[int] = None
    input_cost_isk: Optional[int] = None
    input_freight_isk: Optional[int] = None
    jita_sell: Optional[int] = None
    jita_buy: Optional[int] = None
    jita_avg_7d: Optional[int] = None
    conversion_isk_per_lp_sell: Optional[float] = None
    conversion_isk_per_lp_buy: Optional[float] = None
    conversion_isk_per_lp_avg_7d: Optional[float] = None
    # Keyed by side: "sell", "buy", "avg_7d".
    conversion_costs: dict[str, LoyaltyOfferConversionCosts] = {}
    volume_1d: Optional[int] = None
    volume_7d: Optional[int] = None
    volume_30d: Optional[int] = None
    kind: str = ""
    updated_at: datetime


class LoyaltyOffersListResponse(Schema):
    items: list[LoyaltyOfferResponse]
    total: int
    limit: int
    offset: int
    rebuilt_at: Optional[datetime] = None


class LoyaltyShipOffer(Schema):
    """A ship whose blueprint the LP store sells for LP and ISK alone."""

    type_id: int
    name: str
    lp_cost: int
    isk_cost: int


class LoyaltyPurchaseDestination(Schema):
    id: int
    name: str


class LoyaltySellOptionsResponse(Schema):
    """Whose LP the signed-in pilot can sell, besides their characters'."""

    # Corporations their characters are in, the main character's first.
    corporations: list[LoyaltyPurchaseDestination]


class LoyaltyBuyOptionsResponse(Schema):
    """What the Buy LP page needs for one currency and the signed-in pilot."""

    ships: list[LoyaltyShipOffer]
    # Where LP (corporations) and blueprints (characters) can go, main first.
    corporations: list[LoyaltyPurchaseDestination]
    characters: list[LoyaltyPurchaseDestination]
    # The order opens a help ticket instead of asking for the ISK at once.
    needs_ticket: bool
    has_discord: bool


class LoyaltyCharacterLpResponse(Schema):
    character_id: int
    character_name: str
    # Null when unknown: no access, or EVE didn't answer.
    lp: Optional[int] = None
    # Signing the character in again would let the page read its LP.
    needs_access: bool = False


class LoyaltyPurchaseItemRequest(Schema):
    type_id: int
    quantity: int


class CreateLoyaltyPurchaseRequest(Schema):
    loyalty_point_id: int
    delivery: Literal["lp", "blueprints"]
    # LP to send. For blueprints it is worked out from the ships.
    quantity: int = 0
    items: list[LoyaltyPurchaseItemRequest] = []
    # A corporation id for LP, a character id for blueprints.
    send_to_id: int
    # The total the buyer saw; refused when prices changed since.
    total_isk: int


class LoyaltyPurchaseItemResponse(Schema):
    type_id: int
    name: str
    quantity: int
    lp_cost: int


class LoyaltyPurchaseResponse(Schema):
    id: int
    # What the buyer writes in the contract's description.
    reference: str
    loyalty_point_id: int
    corporation_id: int
    status: Literal[
        "answering",
        "awaiting_isk",
        "isk_received",
        "completed",
        "cant_fill",
        "refunded",
        "withdrawn",
    ]
    delivery: Literal["lp", "blueprints"]
    quantity: int
    isk_per_lp: int
    conversion_fee_percent: int
    store_isk: int
    fee_isk: int
    total_isk: int
    send_to_id: int
    send_to_name: str
    contract_to: str
    items: list[LoyaltyPurchaseItemResponse]
    buyer_character_id: int
    buyer_character_name: str
    buyer_corporation_name: str
    uses_ticket: bool
    ticket_url: str
    created_at: datetime
    status_changed_at: datetime

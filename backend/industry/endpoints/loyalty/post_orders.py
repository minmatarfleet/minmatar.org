"""POST /orders - create an LP buy or sell market order."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter
from groups.helpers.feature_access import require_feature
from industry.endpoints.loyalty.auth_helpers import can_manage_buyback
from industry.endpoints.loyalty.schemas import (
    CreateLoyaltyMarketOrderRequest,
    LoyaltyMarketOrderResponse,
)
from industry.endpoints.loyalty.serialization import market_order_response
from industry.helpers.lp_market_orders import (
    EXPRESS,
    LpMarketOrderError,
    create_order,
    pilot_sell_price,
    tier_isk_per_lp,
)
from industry.helpers.lp_purchases import destinations
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointMarketOrder,
)

PATH = "/orders"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Create a loyalty-point buy or sell market order",
    "auth": AuthBearer(),
    "response": {
        201: LoyaltyMarketOrderResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def _price(
    payload: CreateLoyaltyMarketOrderRequest,
    currency: IndustryLoyaltyPoint,
    side: str,
    tier: str,
) -> int:
    """Sell orders and express orders always post at the published tier rate:
    the seller names the quantity, never the price. Only a buy order
    (Conversion Team only) may name its own rate."""
    selling = side == IndustryLoyaltyPointMarketOrder.Side.SELL
    asked = int(payload.isk_per_lp or 0)
    if not selling and tier != EXPRESS and asked > 0:
        return asked
    price = pilot_sell_price if selling else tier_isk_per_lp
    isk_per_lp = price(currency, tier)
    if payload.expected_isk_per_lp not in (None, isk_per_lp):
        raise LpMarketOrderError("The price changed. Check it and sell again.")
    return isk_per_lp


def _seller(user, payload: CreateLoyaltyMarketOrderRequest, side: str):
    """(character, corporation) the LP comes from: one of them, or neither."""
    character_id = payload.seller_character_id
    corporation_id = payload.seller_corporation_id
    if corporation_id is not None:
        if side != IndustryLoyaltyPointMarketOrder.Side.SELL or character_id:
            raise LpMarketOrderError(
                "Sell from one character or one corporation."
            )
        name = dict(destinations(user)[0]).get(corporation_id)
        if name is None:
            raise LpMarketOrderError(
                "Pick a corporation one of your characters is in. If it is "
                "missing, try again in a minute."
            )
        return None, (corporation_id, name)
    if character_id is None:
        return None, None
    character = EveCharacter.objects.filter(
        owned_by_q(user.pk), character_id=character_id
    ).first()
    if character is None:
        raise LpMarketOrderError("Pick one of your characters.")
    return character, None


def post_orders(request, payload: CreateLoyaltyMarketOrderRequest):
    side = (payload.side or "").strip().lower()
    if side not in (
        IndustryLoyaltyPointMarketOrder.Side.BUY,
        IndustryLoyaltyPointMarketOrder.Side.SELL,
    ):
        return 400, ErrorResponse(detail="side must be 'buy' or 'sell'.")

    if side == IndustryLoyaltyPointMarketOrder.Side.SELL:
        denied = require_feature(request.user, "industry.loyalty.trade")
        if denied:
            return denied
    elif not can_manage_buyback(request.user):
        return 403, ErrorResponse(detail="feature_denied")

    if payload.quantity is None or int(payload.quantity) <= 0:
        return 400, ErrorResponse(
            detail="quantity must be a positive integer."
        )

    currency = IndustryLoyaltyPoint.objects.filter(
        pk=payload.loyalty_point_id, is_active=True
    ).first()
    if not currency:
        return 404, ErrorResponse(detail="Loyalty point currency not found.")

    tier = (payload.tier or "").strip().lower() or "standard"
    try:
        seller, seller_corporation = _seller(request.user, payload, side)
        isk_per_lp = _price(payload, currency, side, tier)
        order = create_order(
            currency=currency,
            side=side,
            quantity=int(payload.quantity),
            isk_per_lp=isk_per_lp,
            created_by=request.user,
            notes=(payload.notes or "").strip(),
            destination_character_name=(
                payload.destination_character_name or ""
            ).strip(),
            tier=tier,
            seller=seller,
            seller_corporation=seller_corporation,
        )
    except LpMarketOrderError as exc:
        return 400, ErrorResponse(detail=str(exc))
    order = (
        IndustryLoyaltyPointMarketOrder.objects.select_related(
            "loyalty_point", "created_by", "claimed_by"
        )
        .prefetch_related("claims__claimed_by")
        .get(pk=order.pk)
    )
    return 201, market_order_response(order)

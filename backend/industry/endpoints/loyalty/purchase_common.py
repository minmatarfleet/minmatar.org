"""Shared by the endpoints for pilots buying LP from us."""

from app.errors import ErrorResponse
from industry.endpoints.loyalty.auth_helpers import can_manage_buyback
from industry.endpoints.loyalty.schemas import (
    LoyaltyPurchaseItemResponse,
    LoyaltyPurchaseResponse,
)
from industry.helpers.lp_purchase_discord import ticket_url
from industry.helpers.lp_purchases import (
    BUYER_ACTIONS,
    LpPurchaseError,
    act,
)
from industry.models import IndustryLoyaltyPointPurchase


def purchases():
    """Orders with everything ``purchase_response`` reads."""
    return IndustryLoyaltyPointPurchase.objects.select_related(
        "loyalty_point", "ticket"
    ).prefetch_related("items")


def purchase_response(
    purchase: IndustryLoyaltyPointPurchase,
) -> LoyaltyPurchaseResponse:
    return LoyaltyPurchaseResponse(
        id=purchase.pk,
        reference=purchase.reference,
        loyalty_point_id=purchase.loyalty_point_id,
        corporation_id=purchase.loyalty_point.corporation_id,
        status=purchase.status,
        delivery=purchase.delivery,
        quantity=purchase.quantity,
        isk_per_lp=purchase.isk_per_lp,
        conversion_fee_percent=purchase.conversion_fee_percent,
        store_isk=purchase.store_isk,
        fee_isk=purchase.fee_isk,
        total_isk=purchase.total_isk,
        send_to_id=purchase.send_to_id,
        send_to_name=purchase.send_to_name,
        contract_to=purchase.contract_to,
        items=[
            LoyaltyPurchaseItemResponse(
                type_id=item.type_id,
                name=item.type_name,
                quantity=item.quantity,
                lp_cost=item.lp_cost,
            )
            for item in purchase.items.all()
        ],
        buyer_character_id=purchase.buyer_character_id,
        buyer_character_name=purchase.buyer_character_name,
        buyer_corporation_name=purchase.buyer_corporation_name,
        uses_ticket=purchase.uses_ticket,
        ticket_url=ticket_url(purchase),
        created_at=purchase.created_at,
        status_changed_at=purchase.status_changed_at,
    )


def run_action(user, purchase_id: int, action: str):
    """The buyer withdraws; every other step is the LP team's."""
    purchase = purchases().filter(pk=purchase_id).first()
    is_manager = can_manage_buyback(user)
    is_buyer = purchase is not None and purchase.buyer_id == user.pk
    if purchase is None or not (is_manager or is_buyer):
        return 404, ErrorResponse(detail="Order not found.")
    if not (is_buyer if action in BUYER_ACTIONS else is_manager):
        return 403, ErrorResponse(detail="feature_denied")
    try:
        act(purchase_id, action, user)
    except LpPurchaseError as exc:
        return 409, ErrorResponse(detail=str(exc))
    return 200, purchase_response(purchases().get(pk=purchase_id))

"""POST /{order_id}/lp-offers - say how much LP you can put in."""

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveCharacter
from industry.endpoints.orders.schemas import (
    OrderLpOfferRequest,
    OrderLpOfferResponse,
)
from industry.endpoints.orders.serialization import lp_offer_to_response
from industry.helpers.order_supply import order_lp_needs
from industry.models import IndustryOrder, IndustryOrderLpOffer
from onboarding.orders_gate import require_current_orders_onboarding

PATH = "{int:order_id}/lp-offers"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Offer LP for an order, or change the amount you offered",
    "description": (
        "Informal: nothing is sold or paid here. The pilot and the "
        "contractor agree the price between themselves."
    ),
    "auth": AuthBearer(),
    "response": {
        200: OrderLpOfferResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_order_lp_offer(request, order_id: int, payload: OrderLpOfferRequest):
    denied = require_current_orders_onboarding(request)
    if denied is not None:
        return denied

    character = EveCharacter.objects.filter(
        character_id=payload.character_id, user=request.user
    ).first()
    if character is None:
        return 403, ErrorResponse(
            detail="You may only offer LP from your own characters."
        )

    order = IndustryOrder.objects.filter(pk=order_id).first()
    if order is None:
        return 404, ErrorResponse(detail=f"Order {order_id} not found.")
    # Worked out before the lock: the first look-up of a blueprint can be slow.
    need = next(
        (
            row
            for row in order_lp_needs(order)
            if row.corporation_id == payload.corporation_id
        ),
        None,
    )
    if need is None:
        return 400, ErrorResponse(detail="This order doesn't need that LP.")
    if not 0 < payload.quantity <= need.needed:
        return 400, ErrorResponse(
            detail=f"Offer between 1 and {need.needed:,} LP."
        )

    with transaction.atomic():
        order = (
            IndustryOrder.objects.select_for_update()
            .filter(pk=order_id)
            .first()
        )
        if order is None:
            return 404, ErrorResponse(detail=f"Order {order_id} not found.")
        if order.fulfilled_at is not None:
            return 400, ErrorResponse(detail="This order is fulfilled.")
        offer, _ = IndustryOrderLpOffer.objects.update_or_create(
            order=order,
            character=character,
            corporation_id=payload.corporation_id,
            defaults={"quantity": payload.quantity},
        )
    return 200, lp_offer_to_response(offer)

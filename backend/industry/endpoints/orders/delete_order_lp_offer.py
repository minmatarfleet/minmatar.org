"""DELETE /{order_id}/lp-offers/{offer_id} - take back your LP offer."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.models import IndustryOrderLpOffer
from onboarding.orders_gate import require_current_orders_onboarding

PATH = "{int:order_id}/lp-offers/{int:offer_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Remove an LP offer from an order",
    "auth": AuthBearer(),
    "response": {
        204: None,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def delete_order_lp_offer(request, order_id: int, offer_id: int):
    denied = require_current_orders_onboarding(request)
    if denied is not None:
        return denied

    offer = (
        IndustryOrderLpOffer.objects.select_related("character")
        .filter(pk=offer_id, order_id=order_id)
        .first()
    )
    if offer is None:
        return 404, ErrorResponse(detail=f"LP offer {offer_id} not found.")
    if (
        offer.character.user_id != request.user.id
        and not request.user.is_staff
    ):
        return 403, ErrorResponse(
            detail="You may only remove your own LP offer."
        )
    offer.delete()
    return 204, None

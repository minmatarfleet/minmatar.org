"""POST /market/ship-orders/{order_id}/open - show the contract in EVE."""

from app.errors import ErrorResponse
from eveonline.client import (
    CHAR_ESI_SUSPENDED,
    NO_VALID_ACCESS_TOKEN,
    NO_VALID_ESI_TOKEN,
    EsiClient,
)
from market.endpoints.ship_orders.common import AUTH, RESPONSES, denied
from market.models import ShipOrder

PATH = "/ship-orders/{int:order_id}/open"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Open an order's contract in the EVE client",
    "description": (
        "Sent only on the buyer's own click. 409 means the character's "
        "token lacks esi-ui.open_window.v1."
    ),
    "auth": AUTH,
    "response": {
        204: None,
        **RESPONSES,
        404: ErrorResponse,
        409: ErrorResponse,
        502: ErrorResponse,
    },
}

WHERE = "In EVE, open Contracts and look under Assigned to me."


def post_ship_order_open(request, order_id: int):
    if refusal := denied(request.user):
        return refusal
    order = (
        ShipOrder.objects.select_related("character")
        .filter(pk=order_id, buyer=request.user, status=ShipOrder.Status.READY)
        .first()
    )
    if order is None:
        return 404, ErrorResponse(detail="This contract isn't up any more.")
    response = EsiClient(order.character).open_contract_window(
        order.contract_id
    )
    if response.success():
        return 204, None
    if response.response_code in (
        NO_VALID_ESI_TOKEN,
        NO_VALID_ACCESS_TOKEN,
        CHAR_ESI_SUSPENDED,
    ):
        return 409, ErrorResponse(
            detail=(
                f"{order.character.character_name} hasn't given us Desktop "
                f"access. {WHERE}"
            )
        )
    return 502, ErrorResponse(detail=f"EVE didn't answer. {WHERE}")

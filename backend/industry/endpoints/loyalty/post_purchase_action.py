"""POST /purchases/{id}/action - move an order to buy LP one step."""

from typing import Literal

from ninja import Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.loyalty.purchase_common import run_action
from industry.endpoints.loyalty.schemas import LoyaltyPurchaseResponse

PATH = "/purchases/{int:purchase_id}/action"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Withdraw your order, or work a buyer's (LP team)",
    "auth": AuthBearer(),
    "response": {
        200: LoyaltyPurchaseResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
}


class LoyaltyPurchaseActionRequest(Schema):
    action: Literal[
        "take", "isk_received", "sent", "cant_fill", "refund", "withdraw"
    ]


def post_purchase_action(
    request, purchase_id: int, payload: LoyaltyPurchaseActionRequest
):
    return run_action(request.user, purchase_id, payload.action)

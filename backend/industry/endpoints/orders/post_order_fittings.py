"""POST /{order_id}/fittings - make a purchase list for ships on the order."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from industry.endpoints.orders.schemas import (
    OrderFittingsCreatedResponse,
    OrderFittingsRequest,
)
from industry.helpers.order_fittings import chosen_fits
from industry.models import IndustryOrder
from market.helpers.fitting_buy_create import create_fitting_buy_order

PATH = "{int:order_id}/fittings"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Make a fitting order for the viewer's ships on an order",
    "description": (
        "The fitting order is a list the pilot buys from themselves: "
        "nothing is bought or moved for them."
    ),
    "auth": AuthBearer(),
    "response": {
        201: OrderFittingsCreatedResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_order_fittings(request, order_id: int, payload: OrderFittingsRequest):
    denied = require_feature(request.user, "market.fitting_buy_orders.create")
    if denied:
        return denied
    order = (
        IndustryOrder.objects.select_related("character")
        .filter(pk=order_id)
        .first()
    )
    if order is None:
        return 404, ErrorResponse(detail=f"Order {order_id} not found.")
    fittings, custom_fits, error = chosen_fits(
        request.user, order, payload.lines
    )
    if error:
        return 400, ErrorResponse(detail=error)
    purchase_list = create_fitting_buy_order(
        request.user,
        fittings=fittings,
        custom_fits=custom_fits,
        industry_order=order,
    )
    return 201, OrderFittingsCreatedResponse(id=purchase_list.pk)

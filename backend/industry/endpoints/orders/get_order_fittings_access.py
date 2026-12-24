"""GET /{order_id}/fittings/access - does the viewer have the Fittings tab?"""

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from industry.endpoints.orders.schemas import OrderFittingsAccessResponse
from industry.helpers.order_fittings import has_fittings_tab
from industry.models import IndustryOrder

PATH = "{int:order_id}/fittings/access"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Whether the viewer has anything on an order's Fittings tab",
    "description": "Every tab of the order asks, so nothing is priced here.",
    "auth": AuthBearer(),
    "response": {200: OrderFittingsAccessResponse, 404: ErrorResponse},
}


def get_order_fittings_access(request, order_id: int):
    order = (
        IndustryOrder.objects.select_related("character")
        .filter(pk=order_id)
        .first()
    )
    if order is None:
        return 404, ErrorResponse(detail=f"Order {order_id} not found.")
    return 200, OrderFittingsAccessResponse(
        available=can_use_feature(
            request.user, "market.fitting_buy_orders.create"
        )
        and has_fittings_tab(request.user, order)
    )

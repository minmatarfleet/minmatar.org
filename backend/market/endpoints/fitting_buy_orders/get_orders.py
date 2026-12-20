"""GET /fitting-buy-orders — list globally visible fitting buy orders."""

from django.db.models import Count

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from market.helpers.fitting_buy_serialize import (
    FittingBuyOrderListItemSchema,
    serialize_order_list_item,
)
from market.models.fitting_buy_order import (
    FittingBuyOrder,
    FittingBuyOrderStatus,
)

PATH = "/fitting-buy-orders"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: list[FittingBuyOrderListItemSchema], 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "List fitting buy orders (global)",
}


def get_fitting_buy_orders(
    request,
    status: str | None = None,
    mine: bool = False,
    include_completed: bool = False,
):
    denied = community_denied(request.user)
    if denied:
        return denied
    qs = (
        FittingBuyOrder.objects.select_related("owner")
        .prefetch_related("lines__fitting")
        .annotate(line_count=Count("lines"))
    )
    if status:
        qs = qs.filter(status=status)
    elif not include_completed:
        qs = qs.exclude(
            status__in=FittingBuyOrderStatus.hidden_from_default_list()
        )
    if mine:
        qs = qs.filter(owner=request.user)
    return [
        serialize_order_list_item(order, request.user) for order in qs[:200]
    ]

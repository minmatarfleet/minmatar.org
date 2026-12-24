"""GET /{order_id}/fittings - the viewer's ships to fit and purchase lists."""

from eveuniverse.models import EveType

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from industry.endpoints.orders.schemas import (
    OrderFittingChoice,
    OrderFittingShip,
    OrderFittingsResponse,
    OrderPurchaseList,
    OrderPurchaseListShip,
)
from industry.helpers.delivery_location import shown_location
from industry.helpers.order_fittings import purchase_lists, ships_to_fit
from industry.models import IndustryOrder

PATH = "{int:order_id}/fittings"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Ships the viewer has to fit on an order, and their lists",
    "description": (
        "A builder gets the ships they claimed on lines with the fitting "
        "included; the order's owner gets the other ships. Needs "
        "market.fitting_buy_orders.create, like fitting orders."
    ),
    "auth": AuthBearer(),
    "response": {
        200: OrderFittingsResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def get_order_fittings(request, order_id: int):
    denied = require_feature(request.user, "market.fitting_buy_orders.create")
    if denied:
        return denied
    order = (
        IndustryOrder.objects.select_related("character", "location")
        .filter(pk=order_id)
        .first()
    )
    if order is None:
        return 404, ErrorResponse(detail=f"Order {order_id} not found.")

    location = shown_location(request.user, order.location)
    lists = purchase_lists(request.user, order)
    ship_names = dict(
        EveType.objects.filter(
            pk__in={
                line.fit_ship_id
                for row, _ in lists
                for line in row.lines.all()
            }
        ).values_list("pk", "name")
    )
    return 200, OrderFittingsResponse(
        location_name=(
            (location.short_name or location.location_name) if location else ""
        ),
        ships=[
            OrderFittingShip(
                item_id=ship.item.pk,
                eve_type_id=ship.item.eve_type_id,
                eve_type_name=ship.item.eve_type.name,
                quantity=ship.quantity,
                fitting_included=ship.item.fitting_included,
                fits=[
                    OrderFittingChoice(
                        fitting_id=fit.fitting.pk if fit.fitting else None,
                        name=fit.name,
                        isk=fit.isk,
                    )
                    for fit in ship.fits
                ],
            )
            for ship in ships_to_fit(request.user, order)
        ],
        purchase_lists=[
            OrderPurchaseList(
                id=row.pk,
                status=row.status,
                guide_step=step,
                ships=[
                    OrderPurchaseListShip(
                        eve_type_id=line.fit_ship_id,
                        eve_type_name=ship_names.get(
                            line.fit_ship_id, line.fit_name
                        ),
                        quantity=line.quantity,
                    )
                    for line in row.lines.all()
                ],
            )
            for row, step in lists
        ],
    )

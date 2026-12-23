"""GET "" - list industry orders with location, flat items and assignees (public)."""

from typing import List

from authentication import AuthLenient
from industry.endpoints.orders.schemas import (
    OrderAssigneeResponse,
    OrderItemQuantityResponse,
    OrderListItemResponse,
    OrderLocationResponse,
)
from industry.endpoints.orders.serialization import (
    order_line_profit_per_unit,
    order_line_target_unit_price,
)
from industry.helpers.delivery_location import shown_location_ids
from industry.helpers.order_profit_breakdown import (
    stored_profit_per_unit_by_type,
)
from industry.models import IndustryOrder

PATH = ""
METHOD = "get"
ROUTE_SPEC = {
    "summary": "List all industry orders with location, items and assignees",
    "auth": AuthLenient(),
    "response": {200: List[OrderListItemResponse]},
}


def get_orders(request):
    orders = list(
        IndustryOrder.objects.all()
        .select_related("character", "location")
        .prefetch_related(
            "items__eve_type",
            "items__assignments__character",
        )
        .order_by("-created_at")
    )
    shown = shown_location_ids(
        request.user, (order.location_id for order in orders)
    )
    result = []
    for order in orders:
        profit_by_type = stored_profit_per_unit_by_type(order)
        items_flat = []
        for item in order.items.all():
            items_flat.append(
                OrderItemQuantityResponse(
                    eve_type_id=item.eve_type_id,
                    eve_type_name=item.eve_type.name,
                    quantity=item.quantity,
                    target_unit_price=order_line_target_unit_price(item),
                    estimated_profit_per_unit=order_line_profit_per_unit(
                        item, profit_by_type
                    ),
                    fitting_included=item.fitting_included,
                )
            )
        seen = set()
        assigned_to_flat = []
        for item in order.items.all():
            for a in item.assignments.all():
                cid = a.character.character_id
                if cid not in seen:
                    seen.add(cid)
                    assigned_to_flat.append(
                        OrderAssigneeResponse(
                            character_id=cid,
                            character_name=a.character.character_name,
                        )
                    )
        result.append(
            OrderListItemResponse(
                id=order.pk,
                created_at=order.created_at,
                needed_by=order.needed_by,
                fulfilled_at=order.fulfilled_at,
                public_short_code=order.public_short_code,
                contract_to=order.contract_to,
                character_id=(
                    order.character.character_id if order.character else None
                ),
                character_name=(
                    order.character.character_name if order.character else ""
                ),
                location=(
                    OrderLocationResponse(
                        location_id=order.location.location_id,
                        location_name=order.location.location_name,
                    )
                    if order.location_id in shown
                    else None
                ),
                items=items_flat,
                assigned_to=assigned_to_flat,
            )
        )
    return result

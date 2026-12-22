"""GET /{order_id} - fetch one order with items and who committed to it (public)."""

from app.errors import ErrorResponse
from authentication import AuthLenient
from campaigns.services import disclosure

from industry.endpoints.orders.schemas import (
    OrderDetailResponse,
    OrderLocationResponse,
)
from industry.endpoints.orders.serialization import (
    order_blueprint_coordinators_response,
    order_item_to_response,
    order_lp_stockpiles_response,
    order_mineral_coordinators_response,
    order_pi_coordinators_response,
)
from industry.helpers.delivery_location import (
    order_location_fields,
    shown_location,
)
from industry.helpers.order_manage import is_order_manager
from industry.helpers.order_profit_breakdown import (
    can_refresh_order_profit_breakdown,
    stored_profit_per_unit_by_type,
)
from industry.models import IndustryOrder

PATH = "{int:order_id}"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Get a single order with items and who has committed to each item",
    "auth": AuthLenient(),
    "response": {
        200: OrderDetailResponse,
        404: ErrorResponse,
    },
}


def get_order(request, order_id: int):
    try:
        order = (
            IndustryOrder.objects.filter(pk=order_id)
            .select_related("character", "location", "campaign")
            .prefetch_related(
                "items__eve_type",
                "items__assignments__character",
                "blueprint_coordinators__character",
                "blueprint_coordinators__eve_types",
                "mineral_coordinators__character",
                "mineral_coordinators__eve_types",
                "pi_coordinators__character",
                "pi_coordinators__eve_types",
            )
            .get()
        )
    except IndustryOrder.DoesNotExist:
        return 404, ErrorResponse(detail=f"Order {order_id} not found.")
    profit_by_type = stored_profit_per_unit_by_type(order)
    location = shown_location(request.user, order.location)
    campaign = order.campaign
    if campaign and not disclosure.is_known_to(request.user, campaign):
        campaign = None
    # Order managers edit the campaign by id, so theirs stays set.
    campaign_id = (
        order.campaign_id
        if campaign or is_order_manager(request.user)
        else None
    )
    # Mineral/PI BOM options are expensive (plan_build per line). Load them
    # via GET /orders/{id}/material-options when the coordinators UI needs them.
    return 200, OrderDetailResponse(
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
        campaign_slug=campaign.slug if campaign else None,
        campaign_id=campaign_id,
        location=(
            OrderLocationResponse(**order_location_fields(location))
            if location
            else None
        ),
        items=[
            order_item_to_response(order, item, profit_by_type)
            for item in order.items.all()
        ],
        lp_stockpiles=order_lp_stockpiles_response(order),
        blueprint_coordinators=order_blueprint_coordinators_response(order),
        mineral_coordinators=order_mineral_coordinators_response(order),
        pi_coordinators=order_pi_coordinators_response(order),
        mineral_options=[],
        pi_options=[],
        profit_breakdown_computed_at=order.profit_breakdown_computed_at,
        can_refresh_profit_breakdown=can_refresh_order_profit_breakdown(order),
    )

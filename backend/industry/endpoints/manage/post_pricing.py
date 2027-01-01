"""POST /pricing - add catalog entries the alliance builds."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveuniverse.models import EveType
from industry.endpoints.manage.schemas import (
    ManageProductAdd,
    ManageProductResponse,
)
from industry.helpers.order_manage import (
    add_produced_products,
    is_order_manager,
)

PATH = "/pricing"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Add products we build, so pilots can order them",
    "auth": AuthBearer(),
    "response": {
        200: List[ManageProductResponse],
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_pricing(request, payload: ManageProductAdd):
    if not is_order_manager(request.user):
        return 403, ErrorResponse(detail="Order managers only.")
    wanted = list(dict.fromkeys(payload.type_ids))
    types = EveType.objects.select_related("eve_group").in_bulk(wanted)
    missing = [str(pk) for pk in wanted if pk not in types]
    if missing:
        return 404, ErrorResponse(
            detail=f"Item {', '.join(missing)} not found."
        )
    products, error = add_produced_products(
        request.user, [types[pk] for pk in wanted]
    )
    if error:
        return 400, ErrorResponse(detail=error)
    return [
        ManageProductResponse(
            type_id=product.eve_type_id,
            name=product.eve_type.name,
            strategy=product.strategy,
            can_produce=True,
        )
        for product in products
    ]

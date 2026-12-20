"""PATCH /pricing/{type_id} - change how a catalog entry is sourced."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.manage.schemas import (
    ManageProductPatch,
    ManageProductResponse,
)
from industry.helpers.order_manage import (
    is_order_manager,
    set_product_strategy,
)
from industry.models import IndustryProduct, Strategy

PATH = "/pricing/{int:type_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Set a catalog entry's strategy (changes its build cost plan)",
    "auth": AuthBearer(),
    "response": {
        200: ManageProductResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def patch_pricing(request, type_id: int, payload: ManageProductPatch):
    if not is_order_manager(request.user):
        return 403, ErrorResponse(detail="Order managers only.")
    product = (
        IndustryProduct.objects.select_related("eve_type")
        .filter(eve_type_id=type_id)
        .first()
    )
    if product is None:
        return 404, ErrorResponse(detail=f"Catalog entry {type_id} not found.")
    if payload.strategy not in {choice.value for choice in Strategy}:
        return 400, ErrorResponse(detail="Unknown strategy.")
    error = set_product_strategy(request.user, product, payload.strategy)
    if error:
        return 400, ErrorResponse(detail=error)
    return ManageProductResponse(
        type_id=product.eve_type_id,
        name=product.eve_type.name,
        strategy=product.strategy,
        can_produce=product.blueprint_or_reaction_type_id is not None,
    )

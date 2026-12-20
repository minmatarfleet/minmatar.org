"""GET /pricing - the catalog entries pricing is built from."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.manage.schemas import ManageProductList
from industry.helpers.order_manage import is_order_manager
from industry.models import IndustryProduct, Strategy

PATH = "/pricing"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Catalog entries and their sourcing strategy",
    "auth": AuthBearer(),
    "response": {200: ManageProductList, 403: ErrorResponse},
}


def get_pricing(request, q: str = ""):
    if not is_order_manager(request.user):
        return 403, ErrorResponse(detail="Order managers only.")
    products = IndustryProduct.objects.select_related("eve_type")
    query = q.strip()[:64]
    if query:
        products = products.filter(eve_type__name__icontains=query)
    return ManageProductList(
        products=[
            {
                "type_id": product.eve_type_id,
                "name": product.eve_type.name,
                "strategy": product.strategy,
                "can_produce": (
                    product.blueprint_or_reaction_type_id is not None
                ),
            }
            for product in products.order_by("eve_type__name")[:50]
        ],
        strategies=[choice.value for choice in Strategy],
    )

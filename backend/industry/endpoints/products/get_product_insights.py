"""GET /products/{product_id}/insights - what it moves, who builds it, what is needed."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from industry.endpoints.products.schemas import ProductInsights
from industry.helpers.product_insights import open_needs, product_insights
from industry.models import IndustryProduct

PATH = "{int:product_id}/insights"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Supply chain insights for an industry product (cached; ready=false while computing)",
    "auth": AuthBearer(),
    "response": {
        200: ProductInsights,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def get_product_insights(request, product_id: int):
    denied = community_denied(request.user)
    if denied:
        return denied
    type_id = (
        IndustryProduct.objects.filter(pk=product_id)
        .values_list("eve_type_id", flat=True)
        .first()
    )
    if type_id is None:
        return 404, ErrorResponse(
            detail=f"Industry product {product_id} not found."
        )
    data = product_insights(product_id)
    if data is None:
        return 200, ProductInsights(ready=False)
    return 200, ProductInsights(ready=True, needed=open_needs(type_id), **data)

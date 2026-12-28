"""GET /products/moved - how much ISK each product moves in a month, and how."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from industry.endpoints.products.schemas import ProductsMoved
from industry.helpers.product_insights import products_moved

PATH = "moved"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "ISK and units each industry product moves a month, by way (cached; ready=false while computing)",
    "auth": AuthBearer(),
    "response": {200: ProductsMoved, 403: ErrorResponse},
}


def get_products_moved(request):
    denied = community_denied(request.user)
    if denied:
        return denied
    products = products_moved()
    if products is None:
        return 200, ProductsMoved(ready=False)
    return 200, ProductsMoved(ready=True, products=products)

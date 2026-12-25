"""delete_item_expectation"""

from django.db import transaction
from app.errors import ErrorResponse
from authentication import AuthBearer
from manage_hub.changes import removed
from market.models import (
    EveMarketItemExpectation,
)
from market.endpoints.hubs.common import (
    allowed,
    forbidden,
)

PATH = "/hubs/{location_id}/expectations/items/{type_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Stop tracking an item at a hub",
    "auth": AuthBearer(),
    "response": {200: dict, 403: ErrorResponse, 404: ErrorResponse},
}


def delete_item_expectation(request, location_id: int, type_id: int):
    if not allowed(request):
        return forbidden()
    deleted = 0
    with transaction.atomic():
        for row in EveMarketItemExpectation.objects.filter(
            location_id=location_id, item_id=type_id
        ):
            removed(
                request.user,
                row,
                f"Item expectation removed: type {type_id} "
                f"at hub {location_id}",
            )
            row.delete()
            deleted += 1
    if not deleted:
        return 404, ErrorResponse.new("Expectation not found")
    return 200, {"deleted": deleted}

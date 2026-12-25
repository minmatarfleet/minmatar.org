from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.schemas import NeededItemRow, NeededItemsResponse
from idle_assets.helpers.access import denied
from idle_assets.helpers.others import needed_from_pilots
from idle_assets.helpers.scopes import ScopeName, scope_for

router = Router(tags=["Idle assets"])


@router.get(
    "/{scope_name}/items",
    response={
        200: NeededItemsResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Items our fitting orders need that pilots have",
)
def get_needed_items(request, scope_name: ScopeName):
    refused = denied(request.user)
    if refused:
        return refused
    scope = scope_for(request.user, scope_name)
    if scope is None:
        return 404, NOT_FOUND
    items, _ = needed_from_pilots(scope)
    return NeededItemsResponse(
        items=[
            NeededItemRow(
                type_id=item.type_id,
                type_name=item.type_name,
                need=item.need,
                have=item.have,
                worth=item.worth,
            )
            for item in items
        ]
    )

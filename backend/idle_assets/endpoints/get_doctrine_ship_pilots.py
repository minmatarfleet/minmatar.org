from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND, pilot_row
from idle_assets.endpoints.schemas import AssetPilot
from idle_assets.helpers.access import denied
from idle_assets.helpers.others import doctrine_ships, pilot_rows
from idle_assets.helpers.places import viewer_stagings
from idle_assets.helpers.scopes import ScopeName, record, scope_for
from idle_assets.models import AssetsRecord

router = Router(tags=["Idle assets"])


@router.get(
    "/{scope_name}/doctrine-ships/{type_id}/pilots",
    response={
        200: list[AssetPilot],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Who has this doctrine ship too far away",
)
def get_doctrine_ship_pilots(request, scope_name: ScopeName, type_id: int):
    refused = denied(request.user)
    if refused:
        return refused
    scope = scope_for(request.user, scope_name)
    if scope is None:
        return 404, NOT_FOUND
    stagings = viewer_stagings(request.user)
    rows = pilot_rows(doctrine_ships(scope, stagings, type_id).far)
    if not rows:
        return 404, NOT_FOUND
    record(
        request.user,
        AssetsRecord.Action.OPENED,
        f"{rows[0].type_name} far away ({scope.name})",
    )
    return [pilot_row(row) for row in rows]

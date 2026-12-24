from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND, pilot_row
from idle_assets.endpoints.schemas import AssetPilot
from idle_assets.helpers.access import denied
from idle_assets.helpers.others import capitals, pilot_rows
from idle_assets.helpers.scopes import ScopeName, record, scope_for
from idle_assets.models import AssetsRecord

router = Router(tags=["Idle assets"])


@router.get(
    "/{scope_name}/capitals/pilots",
    response={
        200: list[AssetPilot],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Whose capitals nobody flies, in one place or everywhere",
)
def get_capital_pilots(
    request, scope_name: ScopeName, location_id: int | None = None
):
    refused = denied(request.user)
    if refused:
        return refused
    scope = scope_for(request.user, scope_name)
    if scope is None:
        return 404, NOT_FOUND
    seen = capitals(scope)
    piles = [
        pile
        for pile in seen.idle
        if location_id is None or pile.location_id == location_id
    ]
    if location_id is not None and not piles:
        return 404, NOT_FOUND
    rows = pilot_rows(piles, seen.flown)
    where = rows[0].place.system_name if rows and location_id else None
    record(
        request.user,
        AssetsRecord.Action.OPENED,
        f"Idle capitals ({scope.name})" + (f" in {where}" if where else ""),
    )
    return [pilot_row(row) for row in rows]

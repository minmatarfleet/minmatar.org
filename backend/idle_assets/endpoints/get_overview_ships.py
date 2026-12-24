from ninja import Query, Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND, place_row
from idle_assets.endpoints.schemas import AssetShipRow, AssetShipsResponse
from idle_assets.helpers.access import denied
from idle_assets.helpers.overview import (
    GroupBy,
    Holding,
    Reason,
    askable,
    filtered,
    holdings,
)
from idle_assets.helpers.places import viewer_stagings
from idle_assets.helpers.scopes import TabName, record, tab_scope
from idle_assets.models import AssetsRecord

router = Router(tags=["Idle assets"])
ROWS_SHOWN = 200


def _ship_row(row: Holding) -> AssetShipRow:
    used = row.use.last_used if row.use else None
    return AssetShipRow(
        type_id=row.kind.type_id,
        type_name=row.kind.name,
        group_name=row.kind.group_name,
        count=row.count,
        worth=row.worth,
        place=place_row(row.place),
        in_asset_safety=row.in_asset_safety,
        reason=row.reason,
        last_used=used.date() if used else None,
        character_id=row.character_id,
        character_name=row.character_name,
        corporation_id=row.corporation_id,
        corporation_name=row.corporation_name,
        pilot_id=row.pilot_id,
        pilot_name=row.pilot_name,
    )


@router.get(
    "/{tab}/ships",
    response={
        200: AssetShipsResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="The ships in one group of an Assets tab, and who has them",
)
def get_overview_ships(
    request,
    tab: TabName,
    by: GroupBy,
    key: int,
    reason: Reason | None = None,
    find: str = Query("", max_length=100),
    corporation_id: int | None = None,
):
    refused = denied(request.user)
    if refused:
        return refused
    scope = tab_scope(request.user, tab)
    if scope is None:
        return 404, NOT_FOUND
    rows = filtered(
        holdings(request.user, scope, corporation_id, {by: key}), reason, find
    )
    if not rows:
        return 404, NOT_FOUND
    piles = {}
    if tab != "mine":
        piles = askable(rows, viewer_stagings(request.user))
        what = {
            "place": f"Ships in {rows[0].place.system_name or 'a structure'}",
            "ship": rows[0].kind.name,
            "corporation": rows[0].corporation_name,
        }.get(by, "One pilot's ships")
        record(request.user, AssetsRecord.Action.OPENED, f"{what} ({tab})")
    return AssetShipsResponse(
        ships=[_ship_row(row) for row in rows[:ROWS_SHOWN]],
        more=max(len(rows) - ROWS_SHOWN, 0),
        askable=sum(pile.count for pile in piles.values()),
    )

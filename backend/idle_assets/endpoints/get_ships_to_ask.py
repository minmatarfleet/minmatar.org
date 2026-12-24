from ninja import Query, Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND, pilot_row, staging_rows
from idle_assets.endpoints.schemas import ShipsToAskResponse
from idle_assets.helpers.access import denied
from idle_assets.helpers.asks import ASKS_A_DAY
from idle_assets.helpers.others import latest_answers, pilot_rows
from idle_assets.helpers.overview import (
    GroupBy,
    Reason,
    askable,
    filtered,
    holdings,
)
from idle_assets.helpers.places import viewer_stagings
from idle_assets.helpers.scopes import ScopeName, record, scope_for
from idle_assets.models import AssetsRecord

router = Router(tags=["Idle assets"])


@router.get(
    "/{scope_name}/ships/ask",
    response={
        200: ShipsToAskResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="The idle ships in one group whose pilots can be asked",
)
def get_ships_to_ask(
    request,
    scope_name: ScopeName,
    by: GroupBy,
    key: int,
    reason: Reason | None = None,
    find: str = Query("", max_length=100),
    corporation_id: int | None = None,
):
    refused = denied(request.user)
    if refused:
        return refused
    scope = scope_for(request.user, scope_name)
    if scope is None:
        return 404, NOT_FOUND
    stagings = viewer_stagings(request.user)
    rows = filtered(
        holdings(request.user, scope, corporation_id, {by: key}), reason, find
    )
    piles = list(askable(rows, stagings).values())
    if not piles:
        return 404, NOT_FOUND
    # Dearest first, and whoever was asked already last: asking the ones that
    # fit brings up the next.
    asked = latest_answers(piles)
    piles.sort(key=lambda pile: pile.key in asked)
    record(
        request.user,
        AssetsRecord.Action.OPENED,
        f"Pilots to ask ({scope.name})",
    )
    used = {
        (row.user_id, row.kind.type_id): row.use.last_used
        for row in rows
        if row.use and row.use.last_used
    }
    return ShipsToAskResponse(
        pilots=[
            pilot_row(row) for row in pilot_rows(piles[:ASKS_A_DAY], used)
        ],
        more=max(len(piles) - ASKS_A_DAY, 0),
        stagings=staging_rows(stagings),
    )

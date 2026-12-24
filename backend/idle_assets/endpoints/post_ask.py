from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.schemas import AssetAskRequest, AssetAskResponse
from idle_assets.helpers.access import denied
from idle_assets.helpers.asks import (
    ASKS_A_DAY,
    NamesAPlace,
    NotFound,
    TooMany,
    ask,
)
from idle_assets.helpers.scopes import ScopeName, scope_for

router = Router(tags=["Idle assets"])


@router.post(
    "/{scope_name}/asks",
    response={
        200: AssetAskResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        429: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Ask pilots to bring a ship or sell an item",
)
def post_ask(request, scope_name: ScopeName, payload: AssetAskRequest):
    refused = denied(request.user)
    if refused:
        return refused
    scope = scope_for(request.user, scope_name)
    if scope is None:
        return 404, NOT_FOUND
    try:
        done = ask(
            request.user,
            scope,
            payload.kind,
            [
                (pile.user_id, pile.type_id, pile.location_id)
                for pile in payload.pilots
            ],
            payload.to_location_id,
            payload.note,
        )
    except NotFound:
        return 404, NOT_FOUND
    except NamesAPlace as place:
        return 400, ErrorResponse(
            detail=f"Leave {place} out of the note: it goes to Discord, "
            "which never says where ships are."
        )
    except TooMany:
        return 429, ErrorResponse(
            detail=f"You can ask {ASKS_A_DAY} pilots a day. "
            "Tick fewer, or go on tomorrow."
        )
    return AssetAskResponse(asked=done.asked, skipped=done.skipped)

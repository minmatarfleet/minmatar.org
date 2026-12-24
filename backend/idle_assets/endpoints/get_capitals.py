from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND, place_row, staging_rows
from idle_assets.endpoints.schemas import CapitalsPlace, IdleCapitalsResponse
from idle_assets.helpers.access import denied
from idle_assets.helpers.others import capitals
from idle_assets.helpers.places import viewer_stagings
from idle_assets.helpers.scopes import ScopeName, scope_for
from idle_assets.helpers.ships import (
    CARRIER_GROUP_ID,
    DREADNOUGHT_GROUP_IDS,
    FORCE_AUXILIARY_GROUP_ID,
    SUPER_GROUP_IDS,
)

router = Router(tags=["Idle assets"])


@router.get(
    "/{scope_name}/capitals",
    response={
        200: IdleCapitalsResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Capitals by place, and how many nobody flies",
)
def get_capitals(request, scope_name: ScopeName):
    refused = denied(request.user)
    if refused:
        return refused
    scope = scope_for(request.user, scope_name)
    if scope is None:
        return 404, NOT_FOUND
    rows = capitals(scope).places()
    return IdleCapitalsResponse(
        idle=sum(row.idle for row in rows),
        total=sum(row.total for row in rows),
        sees_supers=scope.sees_supers,
        places=[
            CapitalsPlace(
                place=place_row(row.place),
                dreadnoughts=sum(
                    row.groups[group] for group in DREADNOUGHT_GROUP_IDS
                ),
                carriers=row.groups[CARRIER_GROUP_ID],
                force_auxiliaries=row.groups[FORCE_AUXILIARY_GROUP_ID],
                supers=sum(row.groups[group] for group in SUPER_GROUP_IDS),
                idle=row.idle,
                total=row.total,
            )
            for row in rows
            # Where somebody flies theirs is none of our business here.
            if row.idle or scope.sees_supers
        ],
        stagings=staging_rows(viewer_stagings(request.user)),
    )

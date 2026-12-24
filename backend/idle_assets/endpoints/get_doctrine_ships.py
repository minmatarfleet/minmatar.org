from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND, staging_rows
from idle_assets.endpoints.schemas import (
    DoctrineShipRow,
    FarDoctrineShipsResponse,
)
from idle_assets.helpers.access import denied
from idle_assets.helpers.others import doctrine_ships
from idle_assets.helpers.places import viewer_stagings
from idle_assets.helpers.scopes import ScopeName, scope_for

router = Router(tags=["Idle assets"])


@router.get(
    "/{scope_name}/doctrine-ships",
    response={
        200: FarDoctrineShipsResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Doctrine ships nobody flies, away from where we fly",
)
def get_doctrine_ships(request, scope_name: ScopeName):
    refused = denied(request.user)
    if refused:
        return refused
    scope = scope_for(request.user, scope_name)
    if scope is None:
        return 404, NOT_FOUND
    stagings = viewer_stagings(request.user)
    ships = doctrine_ships(scope, stagings).ships
    return FarDoctrineShipsResponse(
        far=sum(ship.elsewhere for ship in ships),
        stagings=staging_rows(stagings),
        ships=[
            DoctrineShipRow(
                type_id=ship.type_id,
                type_name=ship.type_name,
                at=ship.at,
                elsewhere=ship.elsewhere,
            )
            for ship in ships
        ],
    )

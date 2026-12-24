from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from freight.ships.rules import assets_seen
from idle_assets.endpoints.common import hangar_row, is_private
from idle_assets.endpoints.schemas import AllAssetsResponse
from idle_assets.helpers.access import denied
from idle_assets.helpers.mine import hangars
from idle_assets.helpers.ships import pilot_ships
from idle_assets.models import AssetOrganizer

router = Router(tags=["Idle assets"])


@router.get(
    "/mine/everything",
    response={200: AllAssetsResponse, 403: ErrorResponse},
    auth=AuthBearer(),
    summary="Every ship of the pilot's own, by place",
)
def get_mine_everything(request):
    refused = denied(request.user)
    if refused:
        return refused
    return AllAssetsResponse(
        assets_seen=assets_seen(request.user),
        private=is_private(request.user),
        organizers=AssetOrganizer.objects.count(),
        hangars=[
            hangar_row(hangar) for hangar in hangars(pilot_ships(request.user))
        ],
    )

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.schemas import AssetsAccessResponse
from idle_assets.helpers.access import denied
from idle_assets.helpers.exports import is_hauler
from idle_assets.helpers.scopes import scope_for

router = Router(tags=["Idle assets"])


@router.get(
    "/access",
    response={200: AssetsAccessResponse, 403: ErrorResponse},
    auth=AuthBearer(),
    summary="Which Assets tabs the pilot has",
)
def get_access(request):
    refused = denied(request.user)
    if refused:
        return refused
    return AssetsAccessResponse(
        corporation=scope_for(request.user, "corporation") is not None,
        alliance=scope_for(request.user, "alliance") is not None,
        settings=request.user.is_superuser,
        exports=is_hauler(request.user),
    )

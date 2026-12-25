from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.schemas import (
    AssetsPrivacyRequest,
    AssetsPrivacyResponse,
)
from idle_assets.helpers.access import denied
from idle_assets.models import PrivateAssets

router = Router(tags=["Idle assets"])


@router.put(
    "/privacy",
    response={200: AssetsPrivacyResponse, 403: ErrorResponse},
    auth=AuthBearer(),
    summary="Keep the pilot's own assets to themselves, or not",
)
def put_privacy(request, payload: AssetsPrivacyRequest):
    refused = denied(request.user)
    if refused:
        return refused
    if payload.private:
        PrivateAssets.objects.get_or_create(user=request.user)
    else:
        PrivateAssets.objects.filter(user=request.user).delete()
    return AssetsPrivacyResponse(private=payload.private)

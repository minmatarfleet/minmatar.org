"""One endpoint: see the function below."""

from __future__ import annotations


from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.services import disclosure
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_manage, _denied
from campaigns.models import (
    CampaignFitting,
)


@router.delete(
    "/{slug}/fittings/{row_id}",
    response={200: dict, 403: ErrorResponse},
    auth=AuthBearer(),
)
def delete_fitting(request, slug: str, row_id: int):
    campaign = disclosure.campaign_or_404(request.user, slug)
    if not _can_manage(request.user, campaign):
        return _denied(request.user)
    get_object_or_404(CampaignFitting, id=row_id, campaign=campaign).delete()
    return {"deleted": True}

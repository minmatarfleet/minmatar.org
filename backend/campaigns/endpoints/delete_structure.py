"""One endpoint: see the function below."""

from __future__ import annotations


from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.services import disclosure
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_edit, _denied
from campaigns.models import (
    CampaignStructure,
)


@router.delete(
    "/{slug}/structures/{structure_id}",
    response={200: dict, 403: ErrorResponse},
    auth=AuthBearer(),
)
def delete_structure(request, slug: str, structure_id: int):
    campaign = disclosure.campaign_or_404(request.user, slug)
    if not _can_edit(request.user, campaign, "structures"):
        return _denied(request.user)
    get_object_or_404(
        CampaignStructure, id=structure_id, campaign=campaign
    ).delete()
    return {"deleted": True}

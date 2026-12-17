"""One endpoint: see the function below."""

from __future__ import annotations


from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_edit, _denied
from campaigns.models import (
    Campaign,
    CampaignParty,
)


@router.delete(
    "/{slug}/parties/{party_id}",
    response={200: dict, 403: ErrorResponse},
    auth=AuthBearer(),
)
def delete_party(request, slug: str, party_id: int):
    campaign = get_object_or_404(Campaign, slug=slug)
    if not _can_edit(request.user, campaign, "sides"):
        return _denied(request.user)
    get_object_or_404(CampaignParty, id=party_id, campaign=campaign).delete()
    return {"deleted": True}

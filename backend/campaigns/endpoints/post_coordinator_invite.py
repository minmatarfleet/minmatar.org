"""One endpoint: see the function below."""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.coordinator_helpers import _managed
from campaigns.endpoints.settings_helpers import coordinators_out
from campaigns.models import CampaignCoordinator
from campaigns.services import coordinators as coordinator_service


@router.post(
    "/{slug}/coordinators/{coordinator_id}/invite",
    response={
        200: list[schemas.CampaignCoordinatorOut],
        400: ErrorResponse,
        403: ErrorResponse,
        404: None,
    },
    auth=AuthBearer(),
)
def mail_coordinator(request, slug: str, coordinator_id: int):
    """Eve mail an invited coordinator who isn't on the site yet: what they
    were added to, and how to sign in."""
    campaign, denied = _managed(request, slug)
    if denied:
        return denied
    coordinator = get_object_or_404(
        CampaignCoordinator, campaign=campaign, id=coordinator_id
    )
    try:
        coordinator_service.mail_again(coordinator)
    except coordinator_service.NotMailed as error:
        return 400, {"detail": str(error)}
    return coordinators_out(campaign)

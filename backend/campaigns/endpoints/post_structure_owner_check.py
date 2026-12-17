"""One endpoint: see the function below."""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_scout, _denied
from campaigns.models import Campaign
from campaigns.services import structures as structure_service


@router.post(
    "/{slug}/structures/owner-check",
    response={
        200: schemas.StructureOwnerCheckOut,
        403: ErrorResponse,
        404: None,
    },
    auth=AuthBearer(),
)
def check_structure_owner(
    request, slug: str, payload: schemas.StructureOwnerCheckRequest
):
    """Whether a structure's owner is one of the campaign's enemies, asked
    before a report is added to the campaign."""
    campaign = get_object_or_404(Campaign, slug=slug)
    if not _can_scout(request.user, campaign):
        return _denied(request.user)
    owner = structure_service.check_owner(
        campaign,
        corporation_name=payload.corporation_name,
        corporation_id=payload.corporation_id,
        alliance_name=payload.alliance_name,
        alliance_id=payload.alliance_id,
        solar_system_id=payload.solar_system_id,
        system_name=payload.system_name,
    )
    return {
        "side": owner.side,
        "campaign_name": campaign.name,
        "owner_name": owner.owner_name,
        "ticker": owner.ticker,
        "in_theater": owner.in_theater,
        "needs_confirm": owner.needs_confirm,
    }

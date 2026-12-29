"""One endpoint: see the function below."""

from __future__ import annotations

from app.errors import ErrorResponse
from app.paging import clamp_offset
from authentication import AuthOptional

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.public import _get, _may_read_public
from campaigns.services import theatre

MAX_STRUCTURES = 25


@router.get(
    "/{slug}/structure-losses",
    response={
        200: list[schemas.CampaignStructureLossOut],
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_campaign_structure_losses(
    request, slug: str, limit: int = 3, offset: int = 0
):
    """The newest structures a Hostile lost in the campaign's scope, and
    whether our side or a third party killed it. Page with ``offset``: a
    full page means there may be more."""
    campaign = _get(request, slug)
    denied = _may_read_public(request, campaign)
    if denied:
        return denied
    return theatre.structure_losses(
        campaign,
        max(1, min(limit, MAX_STRUCTURES)),
        offset=clamp_offset(offset),
    )

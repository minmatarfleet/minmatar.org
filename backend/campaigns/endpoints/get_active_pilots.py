"""One endpoint: see the function below."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthOptional

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.public import _get, _may_read_public
from campaigns.services import theatre


@router.get(
    "/{slug}/active-pilots",
    response={
        200: schemas.CampaignActivePilotsOut,
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_campaign_active_pilots(request, slug: str):
    """Pilots seen on a killmail in the campaign's scope in the last 30
    days, per side and per party. Precomputed: ``ready`` is false until
    the first count lands."""
    campaign = _get(request, slug)
    denied = _may_read_public(request, campaign)
    if denied:
        return denied
    counts = theatre.active_pilots(campaign)
    if counts is None:
        return {"ready": False}
    return {"ready": True, **counts}

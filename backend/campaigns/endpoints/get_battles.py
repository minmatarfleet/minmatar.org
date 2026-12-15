"""One endpoint: see the function below."""

from __future__ import annotations

from typing import Literal

from app.errors import ErrorResponse
from authentication import AuthOptional

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.public import _clamp, _get, _may_read_public
from campaigns.services import battle_views


@router.get(
    "/{slug}/battles",
    response={
        200: list[schemas.CampaignBattleOut],
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_campaign_battles(
    request,
    slug: str,
    limit: int = 50,
    offset: int = 0,
    kind: Literal["battle", "kills"] = "battle",
    third_party: bool = False,
):
    """The campaign's battles, newest first: fights found in the killfeed
    (five or more pilots on each side) and battle reports coordinators
    added. ``kind=kills`` lists our smaller fights instead. Third parties'
    fights in the campaign's area (no ally on any mail) come only with
    ``third_party=true``; they never count toward the war. Page with
    ``offset`` (as the killmails endpoint does): a full page means there
    may be more."""
    campaign = _get(request, slug)
    denied = _may_read_public(request, campaign)
    if denied:
        return denied
    return battle_views.battle_rows(
        campaign,
        request.user,
        _clamp(limit),
        kind=kind,
        third_party=third_party,
        offset=offset,
    )

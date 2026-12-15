"""One endpoint: see the function below."""

from __future__ import annotations

from datetime import date
from typing import Literal

from ninja import Query

from app.errors import ErrorResponse
from authentication import AuthOptional

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.get_battles import Show, Size, Sort, battle_filters
from campaigns.endpoints.public import _get, _may_read_public
from campaigns.services import battle_views


@router.get(
    "/{slug}/battles/stats",
    response={
        200: schemas.CampaignBattleStatsOut,
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_campaign_battle_stats(
    request,
    slug: str,
    kind: Literal["battle", "kills"] = "battle",
    third_party: bool = False,
    show: Show | None = None,
    size: Size = "all",
    with_alliance: list[int] = Query(None),
    system: int | None = None,
    day: date | None = None,
    npsi: bool = False,
    report: bool = False,
    multi_system: bool = False,
    sort: Sort = "newest",
):
    """The Battles tab's header for the battles the same filters as
    ``GET /{slug}/battles`` show: how many, ISK we destroyed and ISK of all
    sides, our largest battles, ISK per EVE day (ours and third parties')
    and, for each filter value, how many battles picking it would show.
    Readable by whoever may read the list."""
    campaign = _get(request, slug)
    denied = _may_read_public(request, campaign)
    if denied:
        return denied
    return battle_views.battle_stats(
        campaign,
        battle_filters(
            kind=kind,
            show=show,
            third_party=third_party,
            size=size,
            with_alliance=with_alliance,
            system=system,
            day=day,
            npsi=npsi,
            report=report,
            multi_system=multi_system,
            sort=sort,
        ),
    )

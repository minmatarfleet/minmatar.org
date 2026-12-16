"""One endpoint: see the function below."""

from __future__ import annotations

from datetime import date
from typing import Literal

from ninja import Query

from app.errors import ErrorResponse
from authentication import AuthOptional

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.public import _clamp, _get, _may_read_public
from campaigns.services import battle_views

Show = Literal["ours", "third_party", "all"]
Size = Literal["all", "small", "medium", "large", "huge"]
Sort = Literal["newest", "isk", "pilots"]


def battle_filters(
    *,
    kind: str,
    show: Show | None,
    third_party: bool,
    size: Size,
    with_alliance: list[int] | None,
    system: int | None,
    day: date | None,
    npsi: bool,
    report: bool,
    multi_system: bool,
    sort: Sort,
) -> battle_views.BattleFilters:
    """The list's filters from its query; ``third_party=true`` (the old
    parameter) means ``show=all`` when ``show`` is not given."""
    return battle_views.BattleFilters(
        kind=kind,
        show=show or ("all" if third_party else "ours"),
        size=size,
        alliance_ids=tuple(with_alliance or ()),
        system_id=system,
        day=day,
        npsi=npsi,
        report=report,
        multi_system=multi_system,
        sort=sort,
    )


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
    """The campaign's battles, newest first: fights found in the killfeed
    (five or more pilots on each side) and battle reports coordinators
    added. ``kind=kills`` lists our smaller fights instead.

    Filters: ``show`` (``ours``, the default; ``third_party``: fights in the
    campaign's area with no ally on any mail, never counted toward the war;
    ``all``; the old ``third_party=true`` still means ``all``), ``size`` (a
    tier by ISK we destroyed, and those above it), ``with_alliance`` (any of
    these ally alliances; repeat it), ``system``, ``day`` (an EVE date),
    ``npsi``, ``report`` and ``multi_system``. ``sort``: ``newest``,
    ``isk`` (ISK we destroyed) or ``pilots``. Page with ``offset`` (as the
    killmails endpoint does): a full page means there may be more."""
    campaign = _get(request, slug)
    denied = _may_read_public(request, campaign)
    if denied:
        return denied
    return battle_views.battle_rows(
        campaign,
        request.user,
        _clamp(limit),
        offset=offset,
        filters=battle_filters(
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

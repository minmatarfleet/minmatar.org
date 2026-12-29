from ninja import Query, Router

from app.errors import ErrorResponse
from app.paging import MAX_OFFSET
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.schemas import (
    AssetGroup,
    AssetKindName,
    AssetReasonRow,
    AssetsOverviewResponse,
    AssetsCharacter,
)
from idle_assets.helpers.access import denied
from idle_assets.helpers.mine import own_characters
from idle_assets.helpers.overview import (
    Group,
    GroupBy,
    Reason,
    by_reason,
    filtered,
    groups,
    holdings,
)
from idle_assets.helpers.scopes import TabName, record, tab_scope
from idle_assets.models import AssetsRecord

router = Router(tags=["Idle assets"])
GROUPS_A_PAGE = 50


def _group_row(group: Group, by: GroupBy) -> AssetGroup:
    first = group.first
    name, detail = {
        "corporation": (first.corporation_name, ""),
        "pilot": (first.pilot_name, ""),
        "character": (first.character_name, ""),
        "place": (first.place.system_name or "", first.place.station or ""),
        "ship": (first.kind.name, first.kind.group_name),
    }[by]
    is_alt = first.character_id != first.pilot_id
    return AssetGroup(
        key=group.key,
        name=name,
        detail=detail,
        character_id={
            "pilot": first.pilot_id or first.character_id,
            "character": first.character_id,
        }.get(by),
        corporation_id=(
            first.corporation_id if len(group.corporation_ids) == 1 else None
        ),
        corporation_name=(
            first.corporation_name if len(group.corporation_ids) == 1 else ""
        ),
        main_name=(first.pilot_name if by == "character" and is_alt else None),
        ships=group.ships,
        worth=group.worth,
        pilots=group.pilots,
        characters=group.characters,
        best=[
            AssetKindName(type_id=kind.type_id, type_name=kind.name)
            for kind in group.best
        ],
    )


@router.get(
    "/{tab}/overview",
    response={
        200: AssetsOverviewResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Every ship on one Assets tab, in groups, and why ships are idle",
)
def get_overview(
    request,
    tab: TabName,
    by: GroupBy = "pilot",
    reason: Reason | None = None,
    find: str = Query("", max_length=100),
    corporation_id: int | None = None,
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
):
    refused = denied(request.user)
    if refused:
        return refused
    scope = tab_scope(request.user, tab)
    if scope is None:
        return 404, NOT_FOUND
    rows = holdings(request.user, scope, corporation_id)
    if corporation_id is not None and not rows:
        return 404, NOT_FOUND
    if tab != "mine":
        record(
            request.user,
            AssetsRecord.Action.OPENED,
            f"Assets by {by} ({tab})",
        )
    found = groups(filtered(rows, reason, find), by)
    shown = found[offset : offset + GROUPS_A_PAGE]
    corporations = {row.corporation_id: row.corporation_name for row in rows}
    ((only_id, only_name),) = (
        corporations.items()
        if tab != "mine" and len(corporations) == 1
        else ((None, ""),)
    )
    characters = {row.character_id for row in rows}
    own = own_characters(request.user) if tab == "mine" else []
    return AssetsOverviewResponse(
        ships=sum(row.count for row in rows),
        worth=sum(row.worth for row in rows),
        pilots=len({row.user_id for row in rows}),
        corporations=len(corporations),
        characters=len(own) or len(characters),
        corporation_id=only_id,
        corporation_name=only_name,
        reasons=[
            AssetReasonRow(reason=key, ships=ships, worth=worth)
            for key, ships, worth in by_reason(rows)
        ],
        groups=[_group_row(group, by) for group in shown],
        more=max(len(found) - offset - len(shown), 0),
        read_at=min((row.read_at for row in own if row.read_at), default=None),
        others=[
            AssetsCharacter(
                character_id=row.character_id,
                character_name=row.name,
                corporation_name=row.corporation_name,
                is_read=row.read_at is not None,
                has_ships=row.character_id in characters,
            )
            for row in own
            if row.read_at is None or row.character_id not in characters
        ],
    )

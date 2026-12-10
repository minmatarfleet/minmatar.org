"""GET /capitals/targets - every tracked alliance with its pilot counts."""

from __future__ import annotations

from collections import Counter

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.affiliations.resolve import bloc_for, bloc_map, public_entry
from intel.endpoints.affiliations.common import endpoint
from intel.endpoints.capitals.common import (
    FORBIDDEN,
    can_view,
    is_partial,
    pilot_rows,
)
from intel.endpoints.capitals.schemas import TargetListResponse
from intel.models import CapitalPilot, CapitalTarget, IntelBloc


@endpoint(
    "get",
    "/targets",
    summary="Tracked alliances and their capital pilot counts",
    auth=AuthBearer(),
    response={200: TargetListResponse, 403: ErrorResponse},
)
def get_targets(request):
    if not can_view(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    targets = list(CapitalTarget.objects.filter(is_active=True))
    pilots = list(
        CapitalPilot.objects.filter(
            alliance_id__in=[t.alliance_id for t in targets]
        )
    )
    rows = {row["character_id"]: row for row in pilot_rows(pilots)}
    blocs = bloc_map()
    result = []
    for target in targets:
        members = [p for p in pilots if p.alliance_id == target.alliance_id]
        mine = [rows[p.character_id] for p in members]
        statuses = Counter(row["status"] for row in mine)
        zones = Counter(row["time_zone"] for row in mine if row["time_zone"])
        bloc = public_entry(
            bloc_for(alliance_id=target.alliance_id, blocs=blocs)
        )
        result.append(
            {
                "alliance_id": target.alliance_id,
                "name": target.name,
                "bloc_name": bloc["name"] if bloc else None,
                "pilots": len(mine),
                "active": statuses["active"],
                "inactive": statuses["inactive"],
                "pending": statuses["pending"],
                "hulls": Counter(h for row in mine for h in row["hulls"]),
                "time_zone": zones.most_common(1)[0][0] if zones else None,
                "partial": not target.history_complete or is_partial(members),
                "history_complete": target.history_complete,
                "history_cursor": target.history_cursor,
                "synced_on": target.synced_on,
            }
        )
    result.sort(key=lambda t: (t["bloc_name"] or t["name"], -t["pilots"]))
    return TargetListResponse(
        targets=result,
        blocs=list(IntelBloc.objects.order_by("name").values("id", "name")),
    )

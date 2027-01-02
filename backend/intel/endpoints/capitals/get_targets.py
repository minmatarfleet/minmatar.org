"""GET /capitals/targets - every tracked alliance with its pilot counts."""

from __future__ import annotations

from collections import Counter

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.affiliations.resolve import bloc_for, bloc_map, public_entry
from intel.endpoints.affiliations.common import endpoint
from intel.capitals.status import status
from intel.endpoints.capitals.common import (
    FORBIDDEN,
    can_view,
    is_partial,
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
    blocs = bloc_map()
    result = []
    for target in targets:
        members = [p for p in pilots if p.alliance_id == target.alliance_id]
        # Counted from the rows: names are only needed on the pilot list.
        statuses = Counter(status(p) for p in members)
        zones = Counter(p.time_zone for p in members if p.time_zone)
        hulls = Counter(
            hull
            for p in members
            for hull in set(p.hull_groups) | set(p.lost_groups)
        )
        bloc = public_entry(
            bloc_for(alliance_id=target.alliance_id, blocs=blocs)
        )
        result.append(
            {
                "alliance_id": target.alliance_id,
                "name": target.name,
                "bloc_name": bloc["name"] if bloc else None,
                "pilots": len(members),
                "active": statuses["active"],
                "inactive": statuses["inactive"],
                "pending": statuses["pending"],
                "hulls": hulls,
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

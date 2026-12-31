"""GET /standings/search?q= - find any group in EVE."""

from __future__ import annotations

from django.db.models import Q

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import endpoint
from intel.endpoints.standings.schemas import StandingSearchResponse
from intel.models import IntelEntity, IntelStanding
from intel.standings.access import (
    VIEW_FORBIDDEN,
    has_records,
    viewer_for,
)
from intel.standings.groups import (
    GROUP_KINDS,
    EsiUnavailable,
    groups_named,
    is_us,
)

MAX_RESULTS = 8
MIN_CHARS = 3


@endpoint(
    "get",
    "/search",
    summary="Find a group by name, with where we stand",
    description=(
        "Part of the name finds a group the site has seen; the full name "
        "finds any alliance or corporation in EVE."
    ),
    auth=AuthBearer(),
    response={200: StandingSearchResponse, 403: ErrorResponse},
)
def get_standing_search(request, q: str = ""):
    viewer = viewer_for(request.user)
    if not viewer.can_view:
        return 403, ErrorResponse(detail=VIEW_FORBIDDEN)
    query = " ".join(q.split())[:100]
    if len(query) < MIN_CHARS:
        return {"results": []}
    known = IntelEntity.objects.filter(
        kind__in=GROUP_KINDS, name__icontains=query
    )
    if not viewer.can_edit:
        # A group nobody saw fight may be known only from a record this viewer
        # can't see. The full name still finds it, as it finds any group.
        known = known.filter(
            Q(sightings__gt=0)
            | Q(standing__isnull=False)
            | has_records(viewer)
        )
    results = [
        {"kind": kind, "id": eve_id, "name": name}
        for kind, eve_id, name in known.order_by(
            "-sightings", "name"
        ).values_list("kind", "eve_id", "name")[: MAX_RESULTS + 1]
    ]
    if not any(r["name"].lower() == query.lower() for r in results):
        try:
            results = groups_named(query) + results
        except EsiUnavailable:
            pass
    results = [r for r in results if not is_us(r["kind"], r["id"])]
    results = results[:MAX_RESULTS]
    standings = {
        (kind, eve_id): standing
        for kind, eve_id, standing in IntelStanding.objects.filter(
            entity__eve_id__in=[r["id"] for r in results]
        ).values_list("entity__kind", "entity__eve_id", "standing")
    }
    return {
        "results": [
            {**r, "standing": standings.get((r["kind"], r["id"]))}
            for r in results
        ]
    }

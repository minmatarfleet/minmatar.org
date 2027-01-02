"""GET /standings/search?q= - find any group in EVE."""

from __future__ import annotations

from django.db.models import Q

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import endpoint
from intel.endpoints.standings.schemas import StandingSearchResponse
from intel.models import IntelCoalitionMember, IntelEntity, IntelStanding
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
from intel.standings.members import COALITION, group_refs

ALLIANCE = IntelEntity.Kind.ALLIANCE
MAX_RESULTS = 8
MIN_CHARS = 3


@endpoint(
    "get",
    "/search",
    summary="Find a group by name, with where we stand",
    description=(
        "Part of the name finds a group the site has seen; the full name "
        "finds any alliance or corporation in EVE. A coalition is found by "
        "its name; kind leaves the others out."
    ),
    auth=AuthBearer(),
    response={200: StandingSearchResponse, 403: ErrorResponse},
)
def get_standing_search(request, q: str = "", kind: str = ""):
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
            | Q(coalition_membership__isnull=False)
            | has_records(viewer)
        )
    if kind:
        known = known.filter(kind=kind)
    results = [
        {"kind": k, "id": eve_id, "name": name}
        for k, eve_id, name in known.order_by(
            "-sightings", "name"
        ).values_list("kind", "eve_id", "name")[: MAX_RESULTS + 1]
    ]
    if not any(r["name"].lower() == query.lower() for r in results):
        try:
            named = groups_named(query)
            results = [
                r for r in named if kind in ("", r["kind"])
            ] + results
        except EsiUnavailable:
            pass
    results = [r for r in results if not is_us(r["kind"], r["id"])]
    found = _with_standing(results[:MAX_RESULTS])
    if kind in ("", COALITION):
        # Nobody sees a coalition fight: it would be last of many.
        found = (_coalitions(query) + found)[:MAX_RESULTS]
    return {"results": found}


def _coalitions(query: str) -> list[dict]:
    coalitions = list(
        IntelEntity.objects.filter(kind=COALITION, name__icontains=query)
        .select_related("standing")
        .order_by("name")[:MAX_RESULTS]
    )
    return [
        {**ref, "standing": coalition.standing.standing}
        for coalition, ref in zip(coalitions, group_refs(coalitions))
    ]


def _with_standing(results: list[dict]) -> list[dict]:
    """Where we stand with each: its coalition's standing when it is in
    one."""
    ids = [r["id"] for r in results]
    standings = {
        (k, eve_id): standing
        for k, eve_id, standing in IntelStanding.objects.filter(
            entity__eve_id__in=ids
        ).values_list("entity__kind", "entity__eve_id", "standing")
    }
    coalitions = {
        member.entity.eve_id: member.coalition
        for member in IntelCoalitionMember.objects.filter(
            entity__eve_id__in=ids
        ).select_related("entity", "coalition__standing")
    }
    found = []
    for r in results:
        coalition = coalitions.get(r["id"]) if r["kind"] == ALLIANCE else None
        found.append(
            {
                **r,
                "standing": (
                    coalition.standing.standing
                    if coalition
                    else standings.get((r["kind"], r["id"]))
                ),
                "coalition": coalition.name if coalition else "",
            }
        )
    return found

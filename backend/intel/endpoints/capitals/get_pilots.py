"""GET /capitals/targets/{alliance_id}/pilots - its pilots, and who left."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters.identity import primary_refs_for_users
from fleets.helpers.scouted_capitals import capitals_row, earlier_counts
from fleets.helpers.visibility import visible_fleets_q
from intel.endpoints.affiliations.common import endpoint
from intel.endpoints.capitals.common import (
    FORBIDDEN,
    can_view,
    is_partial,
    pilot_rows,
)
from intel.endpoints.capitals.schemas import PilotListResponse
from intel.models import CapitalPilot, CapitalSighting, CapitalTarget

MAX_SCOUTED = 20


def _scouted(user, alliance_id: int) -> list[dict]:
    reports = earlier_counts(
        visible_fleets_q(user), alliance_id, limit=MAX_SCOUTED
    )
    scouts = primary_refs_for_users(
        {report.user_id for report in reports if report.user_id}
    )
    rows = []
    for report in reports:
        ref = scouts.get(report.user_id)
        scout = (
            {"character_id": ref[0], "character_name": ref[1]} if ref else None
        )
        rows.append(
            capitals_row(report, report.request.eve_fleet) | {"scout": scout}
        )
    return rows


@endpoint(
    "get",
    "/targets/{alliance_id}/pilots",
    summary="A tracked alliance's capital pilots",
    auth=AuthBearer(),
    response={200: PilotListResponse, 403: ErrorResponse, 404: ErrorResponse},
)
def get_pilots(request, alliance_id: int):
    if not can_view(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    target = CapitalTarget.objects.filter(
        alliance_id=alliance_id, is_active=True
    ).first()
    if target is None:
        return 404, ErrorResponse(detail="That alliance isn't tracked.")
    members = list(CapitalPilot.objects.filter(alliance_id=alliance_id))
    # A subquery: joining the sightings would read one row per killmail.
    moved = list(
        CapitalPilot.objects.filter(
            pk__in=CapitalSighting.objects.filter(
                alliance_id=alliance_id
            ).values("pilot_id")
        ).exclude(alliance_id=alliance_id)
    )
    return PilotListResponse(
        alliance_id=alliance_id,
        name=target.name,
        partial=not target.history_complete or is_partial(members),
        synced_on=target.synced_on,
        pilots=pilot_rows(members),
        moved_on=pilot_rows(moved),
        scouted=_scouted(request.user, alliance_id),
    )

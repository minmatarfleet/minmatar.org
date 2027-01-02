"""DELETE /standings/{kind}/{eve_id} - take a group off the list."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import endpoint
from intel.endpoints.standings.schemas import DoneResponse
from intel.models import IntelEntity, IntelStanding
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.members import is_coalition, joined_problem


@endpoint(
    "delete",
    "/{kind}/{int:eve_id}",
    summary="Take a group off Affiliations",
    description=(
        "Only its standing goes. What was saved about it stays, and "
        "keeps it on the list, under no standing."
    ),
    auth=AuthBearer(),
    response={200: DoneResponse, 400: ErrorResponse, 403: ErrorResponse},
)
def delete_standing(request, kind: str, eve_id: int):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    entity = IntelEntity.objects.filter(kind=kind, eve_id=eve_id).first()
    if entity is None:
        return {"ok": True}
    if is_coalition(entity):
        return 400, ErrorResponse(detail="Break the coalition up instead.")
    if problem := joined_problem(entity):
        return 400, ErrorResponse(detail=problem)
    IntelStanding.objects.filter(entity=entity).delete()
    return {"ok": True}

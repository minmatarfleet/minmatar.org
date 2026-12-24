"""DELETE /standings/{kind}/{eve_id} - take a group off the list."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import endpoint
from intel.endpoints.standings.schemas import DoneResponse
from intel.models import IntelStanding
from intel.standings.access import EDIT_FORBIDDEN, viewer_for


@endpoint(
    "delete",
    "/{kind}/{int:eve_id}",
    summary="Take a group off Affiliations",
    description=(
        "Only its standing goes. What was saved about it stays on its page "
        "and is back on the list when it gets a standing again."
    ),
    auth=AuthBearer(),
    response={200: DoneResponse, 403: ErrorResponse},
)
def delete_standing(request, kind: str, eve_id: int):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    IntelStanding.objects.filter(
        entity__kind=kind, entity__eve_id=eve_id
    ).delete()
    return {"ok": True}

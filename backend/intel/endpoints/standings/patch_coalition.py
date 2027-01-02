"""PATCH /standings/coalitions/{id} - its name, standing and alliances."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import ESI_DOWN, NO_GROUP, endpoint
from intel.endpoints.standings.schemas import (
    CoalitionChangeRequest,
    DoneResponse,
)
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.coalitions import CoalitionError, Form, change
from intel.standings.groups import EsiUnavailable, entity_for


@endpoint(
    "patch",
    "/coalitions/{int:coalition_id}",
    summary="Change a coalition",
    description=(
        "Send the whole form. An alliance left out has no standing any more."
    ),
    auth=AuthBearer(),
    response={
        200: DoneResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def patch_coalition(
    request, coalition_id: int, payload: CoalitionChangeRequest
):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    coalition = entity_for("coalition", coalition_id)
    if coalition is None:
        return 404, ErrorResponse(detail=NO_GROUP)
    try:
        change(coalition, Form(**payload.dict()), request.user)
    except CoalitionError as error:
        return 400, ErrorResponse(detail=str(error))
    except EsiUnavailable:
        return 400, ErrorResponse(detail=ESI_DOWN)
    return {"ok": True}

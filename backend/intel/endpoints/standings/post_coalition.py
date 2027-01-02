"""POST /standings/coalitions - make many alliances one coalition."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import ESI_DOWN, endpoint
from intel.endpoints.standings.schemas import (
    CoalitionRequest,
    CoalitionResponse,
)
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.coalitions import CoalitionError, Form, make
from intel.standings.groups import EsiUnavailable


@endpoint(
    "post",
    "/coalitions",
    summary="Make a coalition",
    description=(
        "Its standing counts for every alliance in it, and agreements they "
        "had cover them all."
    ),
    auth=AuthBearer(),
    response={
        200: CoalitionResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
)
def post_coalition(request, payload: CoalitionRequest):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    try:
        coalition = make(Form(**payload.dict()), request.user)
    except CoalitionError as error:
        return 400, ErrorResponse(detail=str(error))
    except EsiUnavailable:
        return 400, ErrorResponse(detail=ESI_DOWN)
    return {"id": coalition.eve_id}

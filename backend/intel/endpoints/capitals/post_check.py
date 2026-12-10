"""POST /capitals/check - which names in a Local list fly capitals.

Nothing is stored: the shared intel sheet must not show who does.
"""

from __future__ import annotations

from django.db.models.functions import Lower

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.affiliations.common import endpoint
from intel.endpoints.capitals.common import FORBIDDEN, can_view, pilot_rows
from intel.endpoints.capitals.schemas import CheckRequest, CheckResponse
from intel.models import CapitalPilot
from intel.services.paste import LOCAL, PasteError, parse


@endpoint(
    "post",
    "/check",
    summary="Known capital pilots in a Local list",
    auth=AuthBearer(),
    response={200: CheckResponse, 400: ErrorResponse, 403: ErrorResponse},
)
def post_check(request, payload: CheckRequest):
    if not can_view(request.user):
        return 403, ErrorResponse(detail=FORBIDDEN)
    try:
        _, names = parse(payload.text, LOCAL)
    except PasteError as error:
        return 400, ErrorResponse(detail=str(error))
    pilots = CapitalPilot.objects.annotate(lower=Lower("name")).filter(
        lower__in=[name.lower() for name in names]
    )
    return CheckResponse(names=len(names), pilots=pilot_rows(list(pilots)))

"""POST "/applications/{application_id}" - flag an applicant."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.helpers import DualCitizenError
from dual_citizens.leaders import (
    DualCitizenState,
    FlagDualCitizenRequest,
    find_applicant,
    flag_with_reason,
    state,
)

PATH = "/applications/{int:application_id}"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: DualCitizenState,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Flag an applicant as a dual citizen (who reviews the application)",
}


def post_applicant(
    request, application_id: int, payload: FlagDualCitizenRequest
):
    application = find_applicant(request.user, application_id)
    if isinstance(application, tuple):
        return application[0], ErrorResponse(detail=application[1])
    if application.status == "rejected":
        return 400, ErrorResponse(detail="This application was denied.")
    try:
        flag_with_reason(request.user, application.user, payload.reason)
    except DualCitizenError as error:
        return 400, ErrorResponse(detail=error.detail)
    return 200, state(request.user, application.user, reveal_characters=True)

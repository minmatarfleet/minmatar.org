"""GET "/applications/{application_id}" - an applicant's flag, for recruiters."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.leaders import (
    DualCitizenState,
    find_applicant,
    state,
)

PATH = "/applications/{int:application_id}"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: DualCitizenState,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "An applicant's dual citizen flag (who reviews the application)",
}


def get_applicant(request, application_id: int):
    application = find_applicant(request.user, application_id)
    if isinstance(application, tuple):
        return application[0], ErrorResponse(detail=application[1])
    return 200, state(request.user, application.user, reveal_characters=True)

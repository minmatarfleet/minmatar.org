"""DELETE "/applications/{application_id}" - not a dual citizen."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.helpers import DualCitizenError
from dual_citizens.leaders import (
    DualCitizenState,
    find_applicant,
    remove_flag,
    state,
)

PATH = "/applications/{int:application_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "response": {
        200: DualCitizenState,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Remove an applicant's dual citizen flag (who reviews the application)",
}


def delete_applicant(request, application_id: int):
    application = find_applicant(request.user, application_id)
    if isinstance(application, tuple):
        return application[0], ErrorResponse(detail=application[1])
    try:
        remove_flag(request.user, application.user)
    except DualCitizenError as error:
        return 400, ErrorResponse(detail=error.detail)
    return 200, state(request.user, application.user, reveal_characters=True)

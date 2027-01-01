"""POST "/me/answer" - "I'm not a dual citizen", sent to the pilot's CEO."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.endpoints.get_me import my_dual_citizen
from dual_citizens.endpoints.schemas import (
    DualCitizenAnswerRequest,
    MyDualCitizenResponse,
)
from dual_citizens.helpers import DualCitizenError, answer_not_one

PATH = "/me/answer"
METHOD = "post"
ROUTE_SPEC = {
    "response": {200: MyDualCitizenResponse, 400: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "Say you aren't a dual citizen; your CEO decides",
}


def post_me_answer(request, payload: DualCitizenAnswerRequest):
    try:
        answer_not_one(request.user, payload.answer)
    except DualCitizenError as error:
        return 400, ErrorResponse(detail=error.detail)
    return 200, my_dual_citizen(request.user)

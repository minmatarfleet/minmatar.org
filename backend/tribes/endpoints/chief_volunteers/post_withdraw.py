"""POST "/chief-volunteers/{volunteer_id}/withdraw".

The volunteer takes back their waiting offer; the executor's DM says so.
"""

from ninja import Router

from authentication import AuthBearer

from tribes.endpoints.chief_volunteers._answer import (
    RESPONSES,
    answer,
)
from tribes.helpers.chiefs import withdraw

PATH = "/chief-volunteers/{volunteer_id}/withdraw"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Withdraw your own waiting offer to lead a seat.",
    "response": RESPONSES,
    "auth": AuthBearer(),
}

router = Router(tags=["Tribes - Chiefs"])


def post_chief_volunteer_withdraw(request, volunteer_id: int):
    return answer(withdraw, volunteer_id, request.user)


router.post(PATH, **ROUTE_SPEC)(post_chief_volunteer_withdraw)

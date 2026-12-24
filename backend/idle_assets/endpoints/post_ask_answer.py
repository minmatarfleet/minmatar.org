from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.schemas import AssetAskAnswerRequest
from idle_assets.helpers.access import denied
from idle_assets.helpers.asks import NotFound, answer

router = Router(tags=["Idle assets"])


@router.post(
    "/asks/{ask_id}/answer",
    response={204: None, 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
    summary="The pilot's answer to an ask",
)
def post_ask_answer(request, ask_id: int, payload: AssetAskAnswerRequest):
    refused = denied(request.user)
    if refused:
        return refused
    try:
        answer(request.user, ask_id, payload.answer)
    except NotFound:
        return 404, NOT_FOUND
    return 204, None

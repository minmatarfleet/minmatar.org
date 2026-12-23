"""POST /refiners/{character_id}/ask - ask a member to refine your ore."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from industry.endpoints.planner.schemas import AskRefinerRequestSchema
from industry.helpers.refiners import ask_refiner, find_helper

PATH = "refiners/{int:character_id}/ask"
METHOD = "post"
ROUTE_SPEC = {
    # The text is the caller's own and lands in someone's DMs.
    "throttle": [CallerRateThrottle("10/h", scope="ask-refiner")],
    "auth": AuthBearer(),
    "summary": (
        "Send a member who refines for others a Discord message, in the "
        "caller's words, asking them to refine ore"
    ),
    "response": {
        204: None,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_ask_refiner(
    request, character_id: int, payload: AskRefinerRequestSchema
):
    denied = community_denied(request.user)
    if denied is not None:
        return denied
    message = payload.message.strip()
    if not message:
        return 400, ErrorResponse(detail="Write a message first")
    helper = find_helper(request.user, character_id)
    if helper is None:
        return 404, ErrorResponse(
            detail="They don't refine for others anymore. Ask someone else"
        )
    if not ask_refiner(request.user, helper, message):
        return 400, ErrorResponse(
            detail=(
                f"{helper.character.character_name} doesn't take these "
                "messages. Ask someone else"
            )
        )
    return 204, None

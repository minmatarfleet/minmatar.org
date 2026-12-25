"""Who may call the Sourcing endpoints, and how a refusal is told."""

from app.errors import ErrorResponse
from authentication import AuthBearer

# Any signed-in pilot, also from outside the alliance (#3889): what is needed
# and their own claims. Who claimed what, and what is recommended, is only in
# the ``manage`` part of the state, for the market team.
AUTH = AuthBearer()
RESPONSES = {
    400: ErrorResponse,
    401: ErrorResponse,
    403: ErrorResponse,
}


def refused(exc: Exception):
    return 400, ErrorResponse(detail=str(exc))

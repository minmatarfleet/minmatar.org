"""Who may call the Ship orders endpoints, and how a refusal is told."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from market.ship_orders.messages import FEATURE

AUTH = AuthBearer()
RESPONSES = {
    400: ErrorResponse,
    401: ErrorResponse,
    403: ErrorResponse,
}


def denied(user):
    """None for a pilot added to Ship orders, else the 403."""
    return require_feature(user, FEATURE)


def refused(exc: Exception):
    return 400, ErrorResponse(detail=str(exc))

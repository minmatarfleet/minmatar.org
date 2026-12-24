"""Who may call the Ships endpoints, and how a refusal is told."""

from app.errors import ErrorResponse
from freight.ships.rules import FEATURE, can_see_ships
from groups.helpers.feature_access import feature_denied_body

RESPONSES = {400: ErrorResponse, 403: ErrorResponse}


def denied(user):
    """None for a pilot who can see Ships, else the 403."""
    if can_see_ships(user):
        return None
    return 403, feature_denied_body(user, FEATURE)


def refused(exc: Exception):
    return 400, ErrorResponse(detail=str(exc))

"""GET /corporations/{{corporation_id}}/discord/forwarding-rules
(CEO and directors, #3556)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    CorporationForwardingRules,
)
from eveonline.helpers.corporations.forwarding_rules import (
    rules_response,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation

PATH = "corporations/{corporation_id}/discord/forwarding-rules"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: CorporationForwardingRules,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Channels this corporation registered for the fleet schedule and pings (CEO and directors)",
}


def get_corporation_forwarding_rules(request, corporation_id: int):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    return rules_response(corporation)

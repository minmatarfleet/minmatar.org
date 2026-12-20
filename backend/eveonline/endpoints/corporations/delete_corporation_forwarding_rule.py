"""DELETE /corporations/{{corporation_id}}/discord/forwarding-rules/{event}
(CEO and directors, #3556)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    CorporationForwardingRules,
)
from eveonline.helpers.corporations.forwarding_rules import (
    EVENTS,
    remove_rule,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation

PATH = "corporations/{corporation_id}/discord/forwarding-rules/{event}"
METHOD = "delete"
ROUTE_SPEC = {
    "response": {
        200: CorporationForwardingRules,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Stop posting the fleet schedule or fleet pings (CEO and directors)",
}


def delete_corporation_forwarding_rule(
    request, corporation_id: int, event: str
):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    if event not in EVENTS:
        return 404, ErrorResponse(detail="unknown_event")
    return remove_rule(corporation, event)

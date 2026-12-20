"""GET /training/roles - who flies a role most this year, and recent fleets that flew it, for the Fleet Roles guides."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from capabilities.endpoints.schemas import RoleSpotlightResponse
from capabilities.role_spotlight import role_fleets_for, role_spotlight
from groups.helpers.feature_access import community_denied
from fleets.helpers.visibility import limited_to_own_groups, visible_fleets_q

PATH = "/roles"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Who flies a role most this year, and recent fleets that flew it",
    "auth": AuthBearer(),
    "response": {200: RoleSpotlightResponse, 403: ErrorResponse},
}


def get_roles(request, capabilities: str, type_ids: str):
    """capabilities: comma-separated classes; type_ids: the ladder hulls."""
    # Names pilots by hull: community members only.
    denied = community_denied(request.user, include_away=True)
    if denied:
        return denied
    names = [c.strip() for c in capabilities.split(",") if c.strip()]
    ids = [int(p) for p in type_ids.split(",") if p.strip().isdigit()]
    spotlight = role_spotlight(names, ids)
    # The cached answer is everyone's; associates get their own fleets.
    if limited_to_own_groups(request.user):
        fleets, days = role_fleets_for(ids, visible_fleets_q(request.user))
        spotlight = {**spotlight, "fleets": fleets, "fleets_days": days}
    return 200, spotlight

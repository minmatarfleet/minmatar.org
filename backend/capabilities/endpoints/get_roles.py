"""GET /training/roles - who flies a role most this year, and recent fleets that flew it, for the Fleet Roles guides."""

from authentication import AuthBearer
from capabilities.endpoints.schemas import RoleSpotlightResponse
from capabilities.role_spotlight import role_spotlight
from fleets.helpers.visibility import limited_to_own_groups, visible_fleets_q
from fleets.models import EveFleet

PATH = "/roles"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Who flies a role most this year, and recent fleets that flew it",
    "auth": AuthBearer(),
    "response": {200: RoleSpotlightResponse},
}


def get_roles(request, capabilities: str, type_ids: str):
    """capabilities: comma-separated classes; type_ids: the ladder hulls."""
    names = [c.strip() for c in capabilities.split(",") if c.strip()]
    ids = [int(p) for p in type_ids.split(",") if p.strip().isdigit()]
    spotlight = role_spotlight(names, ids)
    # The cached answer is everyone's; associates only get their own fleets.
    if limited_to_own_groups(request.user):
        seen = set(
            EveFleet.objects.filter(
                visible_fleets_q(request.user),
                pk__in=[row["fleet_id"] for row in spotlight["fleets"]],
            ).values_list("pk", flat=True)
        )
        spotlight = {
            **spotlight,
            "fleets": [
                row for row in spotlight["fleets"] if row["fleet_id"] in seen
            ],
        }
    return 200, spotlight

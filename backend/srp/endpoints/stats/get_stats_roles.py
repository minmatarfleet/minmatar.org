"""GET roles — the fleet roles SRP pays for, their ships and claims."""

from pydantic import BaseModel

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from onboarding.srp_gate import require_current_srp_onboarding
from srp.fleet_roles import SrpFleetRole
from srp.stats import role_cards

PATH = "roles"
METHOD = "get"


class SrpRoleShip(BaseModel):
    type_id: int
    name: str
    amount: int
    # Null until its value is known (srp.coverage).
    covered_percent: int | None


class SrpDecidedIsk(BaseModel):
    approved: int
    rejected: int


class SrpRoleResponse(BaseModel):
    role: SrpFleetRole
    covered_percent: int | None
    ships: list[SrpRoleShip]
    recent: SrpDecidedIsk
    all_time: SrpDecidedIsk


ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: list[SrpRoleResponse], 403: ErrorResponse},
    "description": (
        "Each fleet role SRP pays for: its ships, about what share of a "
        "fitted one SRP covers, and the ISK approved and rejected in the "
        "last 90 days (recent) and all time."
    ),
}


def get_srp_stats_roles(request):
    denied = require_feature(
        request.user, "srp.view"
    ) or require_current_srp_onboarding(request)
    if denied:
        return denied
    return role_cards()

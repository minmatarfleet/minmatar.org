"""GET losses — the caller's fleet losses that can still be claimed."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from fleets.endpoints.schemas import EveFleetSrpLossResponse
from groups.helpers.feature_access import require_feature
from onboarding.srp_gate import require_current_srp_onboarding
from srp.losses import claimable_losses

PATH = "losses"
METHOD = "get"


class SrpClaimableLossResponse(EveFleetSrpLossResponse):
    fleet_id: int
    fleet_objective: str


ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[SrpClaimableLossResponse], 403: ErrorResponse},
    "description": (
        "Ships the caller's characters lost in a fleet in the last 7 days "
        "that SRP covers and nobody claimed yet, first to expire first."
    ),
}


def get_srp_losses(request):
    denied = require_feature(
        request.user, "srp.resolve"
    ) or require_current_srp_onboarding(request)
    if denied:
        return denied
    return claimable_losses(request.user)

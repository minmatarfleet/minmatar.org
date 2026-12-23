"""GET /{fleet_id}/my-srp — the caller's losses in this fleet, for SRP."""

from typing import List

from authentication import AuthBearer
from srp.losses import fleet_losses

from fleets.endpoints.helpers import _fleet_authorized
from fleets.endpoints.schemas import EveFleetSrpLossResponse
from fleets.models import EveFleet

PATH = "/{fleet_id}/my-srp"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[EveFleetSrpLossResponse], 403: None, 404: None},
    "description": (
        "Ships the caller's characters lost while in this fleet, and what "
        "became of each: still claimable, waiting, approved, rejected with "
        "the reason, not submitted in time, or not covered. Capsules are left "
        "out, and so is an allied FC's fleet its campaign doesn't cover "
        "(docs/campaigns/ally-fleets.md)."
    ),
}


def get_fleet_my_srp(request, fleet_id: int):
    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if not fleet:
        return 404, None
    if not _fleet_authorized(request, fleet):
        return 403, None
    return fleet_losses(fleet, request.user)

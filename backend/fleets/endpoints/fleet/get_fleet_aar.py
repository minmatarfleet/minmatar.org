"""GET /{fleet_id}/aar — the fleet's after action report, once posted."""

from authentication import AuthBearer

from fleets.endpoints.fleet.aar_access import readable_fleet
from fleets.endpoints.helpers import _fleet_manager
from fleets.endpoints.schemas import FleetAarResponse
from fleets.helpers import aar as reports
from fleets.models import EveFleetAar

PATH = "/{fleet_id}/aar"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: FleetAarResponse, 403: None, 404: None},
    "description": (
        "The after action report written on the site, for anyone who can see "
        "the fleet. 404 until it is posted."
    ),
}


def get_fleet_aar(request, fleet_id: int):
    fleet, error = readable_fleet(request, fleet_id)
    if error:
        return error
    aar = (
        EveFleetAar.objects.select_related(
            "eve_fleet__campaign", "battle_report"
        )
        .filter(eve_fleet=fleet, posted_at__isnull=False)
        .first()
    )
    if aar is None:
        return 404, None
    return reports.response(aar, can_edit=_fleet_manager(request, fleet))

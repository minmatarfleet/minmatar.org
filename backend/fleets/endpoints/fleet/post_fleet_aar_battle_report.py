"""POST /{fleet_id}/aar/battle-report — a report of the chosen fights."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from battlereports.services.create import CreateError

from fleets.endpoints.fleet.aar_access import writable_fleet
from fleets.endpoints.schemas import (
    FleetAarBattleReport,
    FleetAarBattleReportRequest,
)
from fleets.helpers import aar as reports

PATH = "/{fleet_id}/aar/battle-report"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        201: FleetAarBattleReport,
        400: ErrorResponse,
        403: ErrorResponse,
        404: None,
        429: ErrorResponse,
    },
    "description": (
        "Make a battle report (/brs) from some of the fleet's fights. It "
        "goes on the fleet's AAR with replace, or when that is a draft "
        "without one. It builds in the background."
    ),
}


def post_fleet_aar_battle_report(
    request, fleet_id: int, payload: FleetAarBattleReportRequest
):
    fleet, error = writable_fleet(request, fleet_id)
    if error:
        status, body = error
        return status, body or (
            {"detail": "Only the FC can do this."} if status == 403 else None
        )
    try:
        report = reports.make_battle_report(
            fleet, request.user, payload.starts, replace=payload.replace
        )
    except reports.AarError as problem:
        return 400, {"detail": str(problem)}
    except CreateError as problem:
        return problem.status, {"detail": problem.detail}
    return 201, report

"""GET /{fleet_id}/aar/draft — the report to write or edit."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from fleets.endpoints.fleet.aar_access import writable_fleet
from fleets.endpoints.helpers import is_strategic_fc
from fleets.endpoints.schemas import FleetAarResponse
from fleets.helpers import aar as reports
from fleets.helpers.participants import opsec_visible_ids

PATH = "/{fleet_id}/aar/draft"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: FleetAarResponse,
        400: ErrorResponse,
        403: None,
        404: None,
    },
    "description": (
        "What the FC writes on: the saved report, or a new one with the "
        "times, systems and ships killed and lost filled in, and the pilots "
        "it can name. Fleet managers only, once the fleet is over."
    ),
}


def get_fleet_aar_draft(request, fleet_id: int):
    fleet, error = writable_fleet(request, fleet_id)
    if error:
        return error
    names = reports.pilots_by_name(fleet)
    # Capital and cyno pilots stay hidden from other FCs, as on Participants.
    if not is_strategic_fc(request.user):
        visible = opsec_visible_ids(fleet)
        names = {name: pk for name, pk in names.items() if pk in visible}
    return reports.response(
        reports.draft(fleet),
        can_edit=True,
        pilots=[
            {"character_id": pk, "character_name": name}
            for name, pk in sorted(
                names.items(), key=lambda item: item[0].lower()
            )
        ],
    )

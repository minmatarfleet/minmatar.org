"""POST /freight/manage/ships/bookings/{booking_id}/end - end a stuck haul."""

from django.db import transaction

from app.errors import ErrorResponse
from audit.helpers import record_change
from authentication import AuthBearer
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.ships.common import refused
from freight.helpers.changelog import log_changes
from freight.models import FreightChangeLog
from freight.ships import service
from freight.ships.overview import ShipHaulingOverview, overview

PATH = "/manage/ships/bookings/{int:booking_id}/end"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "End a haul whose ships no contract will bring back",
    "auth": AuthBearer(),
    "response": {
        200: ShipHaulingOverview,
        400: ErrorResponse,
        403: ErrorResponse,
    },
}


def post_manage_ships_end(request, booking_id: int):
    by = request.user
    if not can_manage(by):
        return forbidden()
    try:
        with transaction.atomic():
            booking = service.end_booking(booking_id)
            target = f"Ship haul for {booking.character.character_name}"
            log_changes(
                by,
                FreightChangeLog.Target.SETTINGS,
                target,
                [("haul_status", "on_board", "ended")],
            )
            record_change(
                by, f"{target}: ended by hand", screen="freight_routes"
            )
    except service.ShipsError as exc:
        return refused(exc)
    return 200, overview()

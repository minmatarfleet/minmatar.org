"""Which fleet an AAR endpoint works on, and who may."""

from fleets.endpoints.helpers import _fleet_authorized, _fleet_manager
from fleets.helpers.aar import refusal
from fleets.models import EveFleet


def readable_fleet(request, fleet_id: int):
    """``(fleet, None)`` or ``(None, (status, body))`` for the endpoint."""
    fleet = (
        EveFleet.objects.select_related("campaign", "created_by")
        .filter(id=fleet_id)
        .first()
    )
    if fleet is None:
        return None, (404, None)
    if not _fleet_authorized(request, fleet):
        return None, (403, None)
    return fleet, None


def writable_fleet(request, fleet_id: int):
    """The same for its FC and fleet managers, once the fleet is over."""
    fleet, error = readable_fleet(request, fleet_id)
    if error:
        return None, error
    if not _fleet_manager(request, fleet):
        return None, (403, None)
    reason = refusal(fleet)
    if reason:
        return None, (400, {"detail": reason})
    return fleet, None

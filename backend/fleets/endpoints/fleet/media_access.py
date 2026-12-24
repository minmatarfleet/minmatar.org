"""Which fleet a media endpoint works on, and who may."""

from fleets.endpoints.fleet.aar_access import readable_fleet
from fleets.helpers.media import refusal
from fleets.models import EveFleetMedia


def sharing_fleet(request, fleet_id: int):
    """``(fleet, None)`` for anyone who can see a fleet that has flown, or
    ``(None, (status, body))`` for the endpoint."""
    fleet, error = readable_fleet(request, fleet_id)
    if error:
        return None, error
    reason = refusal(fleet)
    if reason:
        return None, (400, {"detail": reason})
    return fleet, None


def shown_media(request, fleet_id: int, media_id: int):
    """The same for one thing shared on a fleet the viewer can see."""
    fleet, error = readable_fleet(request, fleet_id)
    if error:
        return None, error
    media = EveFleetMedia.objects.filter(
        pk=media_id, eve_fleet=fleet, attached=True
    ).first()
    if media is None:
        return None, (404, None)
    media.eve_fleet = fleet
    return media, None

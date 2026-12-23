"""Which fleet a scouting endpoint works on, and who may."""

from fleets.endpoints.fleet.aar_access import readable_fleet
from fleets.helpers.scouting import can_ask, can_scout


def scouted_fleet(request, fleet_id: int):
    """``(fleet, None)`` for the fleet's FC, Strategic FCs and Recon pilots
    who can see the fleet, or ``(None, (status, body))``."""
    fleet, error = readable_fleet(request, fleet_id)
    if error:
        return None, error
    if not (can_ask(request.user, fleet) or can_scout(request.user)):
        return None, (403, None)
    return fleet, None

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel

from srp.endpoints.requests.schemas import SrpFitCheck


class ResolveKillmailRequest(BaseModel):
    external_killmail_link: str
    # Also check the loss against this fleet (fleet_check).
    fleet_id: Optional[int] = None


class CandidateFleetCommanderResponse(BaseModel):
    character_id: int
    character_name: str
    corporation_id: int
    corporation_name: str


class CandidateFleetResponse(BaseModel):
    id: int
    type: str
    start_time: datetime
    objective: str
    fleet_commander: CandidateFleetCommanderResponse
    # The pilot's account was tracked in this fleet's member list.
    in_fleet: bool = False


class FleetCheckResponse(BaseModel):
    """A loss beside the fleet it is claimed from."""

    # Why the claim would be refused, in words for the pilot; null when it
    # can be submitted.
    problem: Optional[str] = None
    # False when only another character on the account was tracked.
    in_fleet: bool
    # Null when the fleet has no fits to compare.
    fit_check: Optional[SrpFitCheck] = None


class ResolveKillmailResponse(BaseModel):
    killmail_time: datetime
    killmail_id: int
    victim_character_id: int
    victim_character_name: str
    ship_type_id: int
    ship_name: str
    candidate_fleets: List[CandidateFleetResponse]
    solar_system_name: str = ""
    # What SRP pays for the hull; 0 when it isn't covered.
    amount: int = 0
    expires_at: datetime
    expired: bool = False
    # A claim for this killmail is waiting or was approved.
    filed: bool = False
    # Only with a fleet_id in the request.
    fleet_check: Optional[FleetCheckResponse] = None

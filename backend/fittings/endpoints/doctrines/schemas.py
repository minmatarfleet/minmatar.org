from datetime import datetime
from typing import List

from pydantic import BaseModel

from fittings.endpoints.eve_fittings.schemas import FittingResponse
from fittings.fleet_role import FleetRole


class PlacedFittingResponse(FittingResponse):
    """A fitting in a doctrine, with what it does there.

    ``fleet_role`` (inherited) is another thing: the guide card this fit is
    the standard fit of.
    """

    # The Fleet Roles guide for what it does. None for Capitals and Alts,
    # which are groups of their own.
    doctrine_role: FleetRole | None = None
    # A reviewer set the role; otherwise it comes from the fit's modules.
    doctrine_role_set: bool = False
    # The doctrine's own ship: what every pilot who can should bring.
    main_ship: bool = False


class DoctrineResponse(BaseModel):
    """Doctrines API Response"""

    id: int
    name: str
    type: str
    created_at: datetime
    updated_at: datetime
    description: str
    primary_fittings: List[PlacedFittingResponse]
    secondary_fittings: List[PlacedFittingResponse]
    support_fittings: List[PlacedFittingResponse]
    utility_fittings: List[PlacedFittingResponse]
    # Added later: older payloads and clients without it read as empty.
    alts_fittings: List[PlacedFittingResponse] = []
    capitals_fittings: List[PlacedFittingResponse]
    sig_ids: List[int]
    location_ids: List[int]
    # True when the doctrine has been soft-deleted. Lists omit those rows;
    # a fetch by id still returns one so past fleets can open it.
    retired: bool = False


class DoctrineFittingResponse(BaseModel):
    """Fitting in a doctrine"""

    fitting_id: int
    fitting_name: str
    role: str

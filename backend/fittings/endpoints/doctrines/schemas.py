from datetime import datetime
from typing import List, Literal

from pydantic import BaseModel, ConfigDict

from fittings.capital_order import CapitalClass, CapitalOrder
from fittings.endpoints.eve_fittings.schemas import FittingResponse
from fittings.fleet_role import FleetRole
from fittings.variant import DoctrineVariant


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
    # Dread, carrier or FAX. None for every other hull.
    capital_class: CapitalClass | None = None
    # The one of its class to bring first, or next. None: no order.
    capital_order: CapitalOrder | None = None
    # The variants it is in. Empty when the doctrine has one line-up.
    variants: List[DoctrineVariant] = []


class StagingVariantResponse(BaseModel):
    """What a fleet from one of the doctrine's stagings starts on."""

    location_id: int
    name: str
    variant: DoctrineVariant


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
    # Whether it has a Navy and an Open variant. Off for most doctrines.
    navy_variant: bool = False
    # The variant its page opens on: the home staging's default, else its
    # first staging's. Null without variants.
    default_variant: DoctrineVariant | None = None
    # Each staging's default, the ones in location_ids only. Without
    # variants, what the editor suggests when someone turns them on.
    staging_variants: List[StagingVariantResponse] = []
    # True when the doctrine has been soft-deleted. Lists omit those rows;
    # a fetch by id still returns one so past fleets can open it.
    retired: bool = False


class DoctrineFittingResponse(BaseModel):
    """Fitting in a doctrine"""

    fitting_id: int
    fitting_name: str
    role: str


class BoardDoctrineResponse(BaseModel):
    doctrine_id: int
    # Null when signed out, or when the site can't see the pilot's skills
    # and ships.
    ready: bool | None = None


class DoctrinePlaceResponse(BaseModel):
    """Doctrines flown from one place."""

    kind: Literal["deployed", "home", "elsewhere"]
    # Null when this viewer may not be told where it is.
    name: str | None = None
    doctrines: List[BoardDoctrineResponse]


class DoctrineBoardResponse(BaseModel):
    places: List[DoctrinePlaceResponse]


class DoctrineGapResponse(BaseModel):
    """The one thing that keeps a pilot from being ready."""

    model_config = ConfigDict(from_attributes=True)

    kind: Literal["elsewhere", "no_ship", "skills"]
    # The ships to name or picture, the best first.
    fitting_ids: List[int]
    # elsewhere: where they are. Null when the site can't name it.
    from_name: str | None = None
    # no_ship: one is for sale where the doctrine is flown, or at home.
    on_contract: bool = False
    # no_ship: the pilot owns one of its hulls, but can't fly it.
    owns_other: bool = False
    # skills: days of training left.
    days: int | None = None


class ShipAwayResponse(BaseModel):
    """A ship of the doctrine the pilot owns, parked somewhere else."""

    model_config = ConfigDict(from_attributes=True)

    fitting_id: int
    from_name: str | None = None


class DoctrineReadinessResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    doctrine_id: int
    # The pilot's main is in the academy: its ships are theirs to fly.
    academy: bool
    # Null when the site can't see the pilot's skills and ships.
    ready: bool | None = None
    ready_fitting_ids: List[int]
    gap: DoctrineGapResponse | None = None
    away: List[ShipAwayResponse]
    # Where to bring a ship. Null when this viewer may not be told.
    to_name: str | None = None
    to_location_id: int | None = None

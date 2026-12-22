"""GET /{doctrine_id} - fetch one doctrine with fittings by role."""

from app.errors import ErrorResponse

from fittings.endpoints.doctrines.schemas import (
    DoctrineResponse,
    PlacedFittingResponse,
)
from fittings.endpoints.eve_fittings.serialization import make_fitting_response
from fittings.helpers.doctrine_specs import never_approved
from fittings.helpers.fleet_roles import doctrine_role, is_main_ship
from fittings.models import (
    DOCTRINE_FITTING_ROLES,
    EveDoctrine,
    EveDoctrineFitting,
)

# What a response reads, so a list costs the same queries as one doctrine.
PREFETCH = (
    "evedoctrinefitting_set__fitting__refits",
    "evedoctrinefitting_set__fitting__tags",
    "locations",
)

PATH = "{int:doctrine_id}"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: DoctrineResponse, 404: ErrorResponse},
}


def get_doctrine(request, doctrine_id: int):
    # Include soft-deleted doctrines: past fleets still open them by id.
    doctrine = (
        EveDoctrine.all_objects.filter(id=doctrine_id)
        .prefetch_related(*PREFETCH)
        .first()
    )
    # A proposed doctrine is not public until it is approved.
    if doctrine is None or (doctrine.retired and never_approved(doctrine)):
        return 404, ErrorResponse(
            detail="Doctrine not found",
        )
    return make_doctrine_response(doctrine)


def _placed_fitting(placement: EveDoctrineFitting) -> PlacedFittingResponse:
    role = doctrine_role(placement)
    return PlacedFittingResponse(
        **make_fitting_response(placement.fitting).model_dump(),
        doctrine_role=role,
        doctrine_role_set=bool(placement.fleet_role),
        main_ship=is_main_ship(role, placement.role),
    )


def make_doctrine_response(doctrine: EveDoctrine) -> DoctrineResponse:
    fittings = {role: [] for role in DOCTRINE_FITTING_ROLES}
    for placement in doctrine.evedoctrinefitting_set.all():
        if placement.role in fittings:
            fittings[placement.role].append(_placed_fitting(placement))
    return DoctrineResponse(
        id=doctrine.id,
        name=doctrine.name,
        type=doctrine.type,
        created_at=doctrine.created_at,
        updated_at=doctrine.updated_at,
        description=doctrine.description,
        **{f"{role}_fittings": rows for role, rows in fittings.items()},
        sig_ids=[],
        location_ids=[
            location.location_id for location in doctrine.locations.all()
        ],
        retired=doctrine.retired,
    )

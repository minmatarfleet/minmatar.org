"""GET /{doctrine_id} - fetch one doctrine with fittings by role."""

from app.errors import ErrorResponse

from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.endpoints.eve_fittings.serialization import make_fitting_response
from fittings.helpers.doctrine_specs import never_approved
from fittings.models import EveDoctrine, EveDoctrineFitting

PATH = "{int:doctrine_id}"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: DoctrineResponse, 404: ErrorResponse},
}


def get_doctrine(request, doctrine_id: int):
    # Include soft-deleted doctrines: past fleets still open them by id.
    doctrine = EveDoctrine.all_objects.filter(id=doctrine_id).first()
    # A proposed doctrine is not public until it is approved.
    if doctrine is None or (doctrine.retired and never_approved(doctrine)):
        return 404, ErrorResponse(
            detail="Doctrine not found",
        )
    return make_doctrine_response(doctrine)


def make_doctrine_response(doctrine: EveDoctrine) -> DoctrineResponse:
    primary_fittings = []
    secondary_fittings = []
    support_fittings = []
    utility_fittings = []
    alts_fittings = []
    capitals_fittings = []
    fittings = (
        EveDoctrineFitting.objects.filter(doctrine=doctrine)
        .select_related("fitting")
        .prefetch_related("fitting__refits", "fitting__tags")
    )
    for doctrine_fitting in fittings:
        fitting = doctrine_fitting.fitting
        fitting_response = make_fitting_response(fitting)
        if doctrine_fitting.role == "primary":
            primary_fittings.append(fitting_response)
        elif doctrine_fitting.role == "secondary":
            secondary_fittings.append(fitting_response)
        elif doctrine_fitting.role == "support":
            support_fittings.append(fitting_response)
        elif doctrine_fitting.role == "utility":
            utility_fittings.append(fitting_response)
        elif doctrine_fitting.role == "alts":
            alts_fittings.append(fitting_response)
        elif doctrine_fitting.role == "capitals":
            capitals_fittings.append(fitting_response)
    doctrine_response = DoctrineResponse(
        id=doctrine.id,
        name=doctrine.name,
        type=doctrine.type,
        created_at=doctrine.created_at,
        updated_at=doctrine.updated_at,
        description=doctrine.description,
        primary_fittings=primary_fittings,
        secondary_fittings=secondary_fittings,
        support_fittings=support_fittings,
        utility_fittings=utility_fittings,
        alts_fittings=alts_fittings,
        capitals_fittings=capitals_fittings,
        sig_ids=[],
        location_ids=[
            location.location_id for location in doctrine.locations.all()
        ],
        retired=doctrine.retired,
    )
    return doctrine_response

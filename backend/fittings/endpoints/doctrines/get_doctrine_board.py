"""GET /board - the doctrines by place, and which the viewer is ready for."""

from authentication import AuthOptional
from fittings.endpoints.doctrines.schemas import (
    BoardDoctrineResponse,
    DoctrineBoardResponse,
    DoctrinePlaceResponse,
)
from fittings.helpers.doctrine_places import doctrine_places
from fittings.helpers.doctrine_readiness import doctrine_states, pilot_ships
from fittings.models import EveDoctrine
from structures.stagings import stagings_for

PREFETCH = ("evedoctrinefitting_set__fitting", "locations")

PATH = "board"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "The doctrines by where they are flown from.",
    "description": (
        "Each deployment, then the home staging. A doctrine flown from "
        "several is in each, and one flown from none of them is under home. "
        "A deployment this viewer may not see has no name. "
        "Signed in, each doctrine says whether the pilot is ready for it."
    ),
    "auth": AuthOptional(),
    "response": {200: DoctrineBoardResponse},
}


def get_doctrine_board(request):
    user = getattr(request, "user", None)
    if not getattr(user, "is_authenticated", False):
        user = None
    doctrines = list(EveDoctrine.objects.prefetch_related(*PREFETCH))
    states = doctrine_states(
        doctrines, pilot_ships(user, doctrines) if user else None
    )
    return DoctrineBoardResponse(
        places=[
            DoctrinePlaceResponse(
                kind=place.kind,
                name=place.name,
                doctrines=[
                    BoardDoctrineResponse(
                        doctrine_id=doctrine.pk, ready=states[doctrine.pk]
                    )
                    for doctrine in place.doctrines
                ],
            )
            for place in doctrine_places(doctrines, stagings_for(user))
        ]
    )

"""GET /{doctrine_id}/readiness - is the pilot ready, and if not, why."""

from app.errors import ErrorResponse
from applications.l3arn import is_academy
from authentication import AuthBearer
from fittings.endpoints.doctrines.get_doctrine_board import PREFETCH
from fittings.endpoints.doctrines.schemas import DoctrineReadinessResponse
from fittings.helpers.doctrine_readiness import pilot_ships, readiness
from fittings.models import EveDoctrine
from structures.stagings import stagings_for

PATH = "{int:doctrine_id}/readiness"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Whether you are ready for a doctrine, and what is missing.",
    "auth": AuthBearer(),
    "response": {200: DoctrineReadinessResponse, 404: ErrorResponse},
}


def get_doctrine_readiness(request, doctrine_id: int):
    doctrine = (
        EveDoctrine.objects.filter(pk=doctrine_id)
        .prefetch_related(*PREFETCH)
        .first()
    )
    if doctrine is None:
        return 404, ErrorResponse(detail="Doctrine not found.")
    ships = pilot_ships(request.user, [doctrine])
    found = readiness(doctrine, ships, stagings_for(request.user))
    return DoctrineReadinessResponse(
        doctrine_id=doctrine.pk,
        academy=ships.academy if ships else is_academy(request.user),
        **{
            name: getattr(found, name)
            for name in (
                "ready",
                "ready_fitting_ids",
                "gap",
                "away",
                "to_name",
                "to_location_id",
            )
        },
    )

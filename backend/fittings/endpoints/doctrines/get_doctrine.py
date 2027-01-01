"""GET /{doctrine_id} - fetch one doctrine with fittings by role."""

from app.errors import ErrorResponse
from authentication import AuthLenient

from fittings.capital_order import capital_classes
from fittings.endpoints.doctrines.schemas import (
    DoctrineResponse,
    PlacedFittingResponse,
    StagingVariantResponse,
)
from fittings.endpoints.eve_fittings.serialization import make_fitting_response
from fittings.helpers.doctrine_places import place_name
from fittings.helpers.doctrine_specs import never_approved
from fittings.helpers.doctrine_variants import (
    default_variant,
    fitting_variants,
    hulls_for,
    suggested_variant,
)
from fittings.helpers.fleet_roles import doctrine_role, is_main_ship
from fittings.models import (
    CAPITALS_ROLE,
    DOCTRINE_FITTING_ROLES,
    EveDoctrine,
    EveDoctrineFitting,
)
from structures.stagings import known_location_ids

# What a response reads, so a list costs the same queries as one doctrine.
PREFETCH = (
    "evedoctrinefitting_set__fitting__refits",
    "evedoctrinefitting_set__fitting__tags",
    "locations",
)

PATH = "{int:doctrine_id}"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthLenient(),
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
    return make_doctrine_response(doctrine, request.user)


def _placed_fitting(
    placement: EveDoctrineFitting, classes: dict, variants: list
) -> PlacedFittingResponse:
    role = doctrine_role(placement)
    return PlacedFittingResponse(
        **make_fitting_response(placement.fitting).model_dump(),
        doctrine_role=role,
        doctrine_role_set=bool(placement.fleet_role),
        main_ship=is_main_ship(role, placement.role),
        capital_class=classes.get(placement.fitting.ship_id),
        capital_order=placement.capital_order or None,
        variants=variants,
    )


def make_doctrine_response(doctrine: EveDoctrine, user) -> DoctrineResponse:
    return make_doctrine_responses([doctrine], user)[0]


def make_doctrine_responses(doctrines, user) -> list[DoctrineResponse]:
    """The doctrines as this user may see them: a location they may not know
    about, such as a campaign's deployment, is left out."""
    doctrines = list(doctrines)
    known = known_location_ids(
        user,
        {
            location.location_id
            for doctrine in doctrines
            for location in doctrine.locations.all()
        },
    )
    classes = capital_classes(
        placement.fitting.ship_id
        for doctrine in doctrines
        for placement in doctrine.evedoctrinefitting_set.all()
        if placement.role == CAPITALS_ROLE
    )
    hulls = hulls_for(
        placement.fitting.ship_id
        for doctrine in doctrines
        if doctrine.navy_variant
        for placement in doctrine.evedoctrinefitting_set.all()
    )
    return [
        _doctrine_response(doctrine, classes, known, hulls)
        for doctrine in doctrines
    ]


def _variant_fields(doctrine: EveDoctrine, locations) -> dict:
    """Whether it has variants, and the default at each of its stagings."""
    # The home staging first: its default is what the page opens on.
    places = sorted(
        locations, key=lambda place: (not place.staging_active, place.pk)
    )
    on = doctrine.navy_variant
    return {
        "navy_variant": on,
        "default_variant": (
            default_variant(doctrine, places[0] if places else None)
            if on
            else None
        ),
        "staging_variants": [
            StagingVariantResponse(
                location_id=place.location_id,
                name=place_name(place.short_name or place.location_name)
                or str(place.location_id),
                variant=(
                    default_variant(doctrine, place)
                    if on
                    else suggested_variant(place)
                ),
            )
            for place in places
        ],
    }


def _doctrine_response(
    doctrine: EveDoctrine, classes: dict, known: set[int], hulls: dict
) -> DoctrineResponse:
    placements = list(doctrine.evedoctrinefitting_set.all())
    variants = (
        fitting_variants(placements, hulls) if doctrine.navy_variant else {}
    )
    locations = [
        location
        for location in doctrine.locations.all()
        if location.location_id in known
    ]
    fittings = {role: [] for role in DOCTRINE_FITTING_ROLES}
    for placement in placements:
        if placement.role in fittings:
            fittings[placement.role].append(
                _placed_fitting(
                    placement,
                    classes,
                    variants.get(placement.pk, []),
                )
            )
    return DoctrineResponse(
        id=doctrine.id,
        name=doctrine.name,
        type=doctrine.type,
        created_at=doctrine.created_at,
        updated_at=doctrine.updated_at,
        description=doctrine.description,
        **{f"{role}_fittings": rows for role, rows in fittings.items()},
        sig_ids=[],
        location_ids=[location.location_id for location in locations],
        **_variant_fields(doctrine, locations),
        retired=doctrine.retired,
    )

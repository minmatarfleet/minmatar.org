"""GET /presets - the alliance's usual stations, one click from the
calculator's From and To."""

from collections import Counter

from ninja import Router

from authentication import AuthLenient
from eveuniverse.models import EveStation
from freight.endpoints.schemas import FreightPresetResponse
from freight.helpers.freeform import (
    Place,
    blocked_reason,
    blocked_station_types,
    visible_locations,
)
from freight.models import EveFreightRoute, FreightSystem

router = Router(tags=["Freight"])

# A short row of choices, not a second station list.
PRESET_LIMIT = 6


def freight_presets(user) -> list[FreightPresetResponse]:
    """The stations the standard routes start or end at, busiest first.

    Freight managers already keep this list by keeping the routes. Only
    stops the calculator can price from anywhere are offered: a freight
    location the pilot may see, in a delivery system, where a jump
    freighter can dock. Shadow routes don't make their stations presets for
    pilots who can't see them.
    """
    routes = (
        EveFreightRoute.objects.available()
        .visible_to(user)
        .filter(is_core=True)
        .values_list("origin_location_id", "destination_location_id")
    )
    counts = Counter(location_id for route in routes for location_id in route)
    if not counts:
        return []
    bank = dict(
        FreightSystem.objects.filter(active=True).values_list(
            "solar_system_id", "name"
        )
    )
    locations = visible_locations(user).filter(
        location_id__in=counts,
        freight_active=True,
        solar_system_id__in=bank,
    )
    station_types = dict(
        EveStation.objects.filter(id__in=counts).values_list(
            "id", "eve_type_id"
        )
    )
    blocked = blocked_station_types()
    presets = []
    for location in locations:
        place = Place(
            location_id=location.location_id,
            name=location.location_name,
            solar_system_id=location.solar_system_id,
            is_structure=location.is_structure,
            station_type_id=(
                None
                if location.is_structure
                else station_types.get(location.location_id)
            ),
        )
        if blocked_reason(place, blocked):
            continue
        presets.append(
            FreightPresetResponse(
                location_id=location.location_id,
                name=location.location_name,
                short_name=location.short_name or location.location_name,
                solar_system_id=location.solar_system_id,
                solar_system_name=bank[location.solar_system_id],
            )
        )
    presets.sort(key=lambda preset: (-counts[preset.location_id], preset.name))
    return presets[:PRESET_LIMIT]


@router.get(
    "/presets",
    auth=AuthLenient(),
    response=list[FreightPresetResponse],
    summary="The alliance's usual pickup and drop-off stations",
)
def get_freight_presets(request):
    return freight_presets(request.auth)

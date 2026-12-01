"""GET /destinations - stations and structures in a bank system."""

from ninja import Router

from authentication import AuthLenient
from freight.endpoints.schemas import (
    FreightDestinationResponse,
    FreightDestinationsResponse,
)
from freight.helpers.freeform import (
    blocked_reason,
    blocked_station_types,
    places_in_system,
)
from freight.models import FreightSystem

router = Router(tags=["Freight"])


@router.get(
    "/destinations",
    auth=AuthLenient(),
    response=FreightDestinationsResponse,
    summary="Stations and structures in a system",
)
def get_freight_destinations(request, system_id: int):
    served = FreightSystem.objects.filter(
        solar_system_id=system_id, active=True
    ).exists()
    blocked = blocked_station_types()
    destinations = []
    for place in places_in_system(system_id, request.auth):
        reason = blocked_reason(place, blocked)
        destinations.append(
            FreightDestinationResponse(
                location_id=place.location_id,
                name=place.name,
                is_structure=place.is_structure,
                station_type_id=place.station_type_id,
                station_type_name=place.station_type_name,
                blocked=reason is not None,
                blocked_reason=reason,
            )
        )
    return FreightDestinationsResponse(
        solar_system_id=system_id, served=served, destinations=destinations
    )

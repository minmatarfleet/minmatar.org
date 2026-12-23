"""GET /popular-routes - the routes pilots really use, one click from a
filled-in From and To."""

from datetime import timedelta

from django.db.models import Count
from django.utils import timezone
from ninja import Router

from authentication import AuthLenient
from eveuniverse.models import EveStation
from freight.endpoints.schemas import (
    FreightPopularRouteResponse,
    FreightQuotePlace,
)
from freight.helpers.freeform import (
    Place,
    blocked_reason,
    blocked_station_types,
    visible_locations,
)
from freight.models import FreightContract, FreightSystem

router = Router(tags=["Freight"])

# A short row of choices, not a route list.
POPULAR_ROUTE_LIMIT = 4
POPULAR_ROUTE_DAYS = 90


def _quotable_places(location_ids) -> dict[int, FreightQuotePlace]:
    """The stops among these the calculator can price from anywhere: a public
    freight location, in a delivery system, where a jump freighter can dock."""
    bank = dict(
        FreightSystem.objects.filter(active=True).values_list(
            "solar_system_id", "name"
        )
    )
    station_types = dict(
        EveStation.objects.filter(id__in=location_ids).values_list(
            "id", "eve_type_id"
        )
    )
    blocked = blocked_station_types()
    places = {}
    for location in visible_locations(None).filter(
        location_id__in=location_ids,
        freight_active=True,
        solar_system_id__in=bank,
    ):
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
        places[location.location_id] = FreightQuotePlace(
            location_id=location.location_id,
            name=location.location_name,
            solar_system_id=location.solar_system_id,
            solar_system_name=bank[location.solar_system_id],
        )
    return places


def freight_popular_routes() -> list[FreightPopularRouteResponse]:
    """The routes with the most finished contracts lately, busiest first.

    Everyone gets the same list, so hidden (shadow) routes are left out for
    everyone. Two stations of one system would read the same on the page, so
    each pair of systems is offered once, between its busiest stations.
    """
    lanes = list(
        FreightContract.objects.visible_to(None)
        .finished()
        .filter(
            date_completed__gte=timezone.now()
            - timedelta(days=POPULAR_ROUTE_DAYS)
        )
        .values_list("start_location_id", "end_location_id")
        .annotate(contracts=Count("pk"))
        .order_by("-contracts", "start_location_id", "end_location_id")
    )
    if not lanes:
        return []
    places = _quotable_places(
        {
            location_id
            for start, end, _ in lanes
            for location_id in (start, end)
        }
    )
    routes = {}
    totals = {}
    for start, end, contracts in lanes:
        origin, destination = places.get(start), places.get(end)
        if origin is None or destination is None:
            continue
        systems = (origin.solar_system_id, destination.solar_system_id)
        if systems[0] == systems[1]:
            continue
        # Busiest first, so the first pair of stations stands for the systems.
        routes.setdefault(
            systems,
            FreightPopularRouteResponse(
                origin=origin, destination=destination
            ),
        )
        totals[systems] = totals.get(systems, 0) + contracts
    ranked = sorted(routes, key=lambda systems: -totals[systems])
    return [routes[systems] for systems in ranked[:POPULAR_ROUTE_LIMIT]]


@router.get(
    "/popular-routes",
    auth=AuthLenient(),
    response=list[FreightPopularRouteResponse],
    summary="The routes with the most finished contracts in the last 90 days",
)
def get_freight_popular_routes(request):
    return freight_popular_routes()

"""GET /standard-routes - standard routes from a pilot's From or into
their To system, to fill both in one pick."""

from typing import Optional

from django.db.models import Q
from ninja import Router

from authentication import AuthLenient
from freight.endpoints.schemas import FreightQuotePlace, FreightStandardRoute
from freight.models import EveFreightRoute, FreightSystem

router = Router(tags=["Freight"])


def _place(location, names) -> FreightQuotePlace:
    return FreightQuotePlace(
        location_id=location.location_id,
        name=location.location_name,
        solar_system_id=location.solar_system_id,
        solar_system_name=names.get(
            location.solar_system_id, location.solar_system_name
        ),
    )


@router.get(
    "/standard-routes",
    auth=AuthLenient(),
    response=list[FreightStandardRoute],
    summary="Standard routes leaving or reaching a system",
)
def get_freight_standard_routes(
    request,
    origin_system_id: Optional[int] = None,
    destination_system_id: Optional[int] = None,
):
    routes = (
        EveFreightRoute.objects.available()
        .visible_to(request.auth)
        .filter(is_core=True, route_type=EveFreightRoute.RouteType.RATE)
        .select_related("origin_location", "destination_location")
    )
    near = Q()
    if origin_system_id:
        near |= Q(origin_location__solar_system_id=origin_system_id)
    if destination_system_id:
        near |= Q(destination_location__solar_system_id=destination_system_id)
    if near:
        routes = routes.filter(near)
    routes = list(routes)
    ids = {
        location.solar_system_id
        for route in routes
        for location in (route.origin_location, route.destination_location)
    }
    names = dict(
        FreightSystem.objects.filter(solar_system_id__in=ids).values_list(
            "solar_system_id", "name"
        )
    )
    out = []
    for route in routes:
        leaves = route.origin_location.solar_system_id == origin_system_id
        out.append(
            FreightStandardRoute(
                route_id=route.id,
                origin=_place(route.origin_location, names),
                destination=_place(route.destination_location, names),
                isk_per_m3=int(route.isk_per_m3),
                group="from" if leaves or not origin_system_id else "into",
            )
        )
    out.sort(
        key=lambda r: (
            r.group != "from",
            r.isk_per_m3,
            r.origin.name,
            r.destination.name,
        )
    )
    return out

"""GET /manage/routes - every route, retired ones included."""

from django.db.models import Q

from authentication import AuthBearer
from app.errors import ErrorResponse
from eveonline.models import EveLocation
from freight.endpoints.manage.common import (
    ManageRoutes,
    RouteLocation,
    can_manage,
    forbidden,
    route_schema,
)
from freight.helpers.freeform import (
    bank_systems,
    full_load_cost,
    isotope_price,
)
from freight.models import EveFreightRoute, FreightPricingSettings

PATH = "/manage/routes"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Freight routes for the editor",
    "auth": AuthBearer(),
    "response": {200: ManageRoutes, 403: ErrorResponse},
}


def get_manage_routes(request):
    if not can_manage(request.user):
        return forbidden()
    routes = list(
        EveFreightRoute.objects.select_related(
            "origin_location", "destination_location"
        ).order_by(
            "origin_location__short_name", "destination_location__short_name"
        )
    )
    systems = bank_systems()
    settings = FreightPricingSettings.load()
    price = isotope_price()
    security = {sid: system.security for sid, system in systems.items()}
    full_loads: dict = {}

    def full_load(route):
        lane = (
            route.origin_location.solar_system_id,
            route.destination_location.solar_system_id,
        )
        if lane not in full_loads:
            full_loads[lane] = full_load_cost(
                *lane, systems=systems, settings=settings, price=price
            )
        return full_loads[lane]

    return 200, ManageRoutes(
        routes=[
            route_schema(r, security=security, freeform_full_load=full_load(r))
            for r in routes
        ],
        locations=[
            RouteLocation(
                location_id=loc.location_id,
                name=loc.location_name,
                short_name=loc.short_name,
            )
            for loc in EveLocation.objects.filter(
                Q(freight_active=True)
            ).order_by("location_name")
        ],
    )

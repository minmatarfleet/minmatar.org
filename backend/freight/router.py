from typing import List, Optional

from django.views.decorators.cache import never_cache
from ninja import Router
from pydantic import BaseModel

from authentication import AuthLenient
from freight.endpoints import router as endpoints_router
from freight.helpers.pricing import (
    FreightContractValidationError,
    route_cost_isk,
    route_max_collateral,
    route_max_m3,
    validate_route_contract,
)
from .models import EveFreightRoute

router = Router(tags=["Freight"])
router.add_decorator(never_cache, mode="view")
router.add_router("", endpoints_router)


class EveFreightLocationResponse(BaseModel):
    location_id: int
    name: str
    short_name: str


class EveFreightRouteResponse(BaseModel):
    route_id: int
    orgin: EveFreightLocationResponse
    destination: EveFreightLocationResponse
    expiration_days: int
    days_to_complete: int
    collateral_modifier: float
    route_type: str
    max_m3: Optional[int] = None
    max_collateral: Optional[int] = None


class EveFreightRouteCostResponse(BaseModel):
    route_id: int
    cost: int


@router.get(
    "/routes", auth=AuthLenient(), response=List[EveFreightRouteResponse]
)
def get_routes(request):
    routes = (
        EveFreightRoute.objects.available()
        .visible_to(request.auth)
        .select_related("origin_location", "destination_location")
    )
    response = []
    for route in routes:
        response.append(
            EveFreightRouteResponse(
                route_id=route.id,
                orgin=EveFreightLocationResponse(
                    location_id=route.origin_location.location_id,
                    name=route.origin_location.location_name,
                    short_name=route.origin_location.short_name,
                ),
                destination=EveFreightLocationResponse(
                    location_id=route.destination_location.location_id,
                    name=route.destination_location.location_name,
                    short_name=route.destination_location.short_name,
                ),
                expiration_days=route.expiration_days,
                days_to_complete=route.days_to_complete,
                collateral_modifier=route.collateral_modifier,
                route_type=route.route_type,
                max_m3=route_max_m3(route),
                max_collateral=route_max_collateral(route),
            )
        )
    return response


@router.get(
    "/routes/{route_id}/cost",
    auth=AuthLenient(),
    response={200: EveFreightRouteCostResponse, 400: dict, 404: dict},
)
def get_route_cost(request, route_id: int, m3: int, collateral: int = 0):
    """
    Rate: isk_per_m3 * m3 + ceil(collateral_modifier * collateral).
    Fixed: flat fee; rejects if m3 exceeds the route maximum.
    Either: rejects collateral over the route's maximum, when it has one.
    """
    route = (
        EveFreightRoute.objects.available()
        .visible_to(request.auth)
        .filter(id=route_id)
        .first()
    )
    if not route:
        return 404, {"detail": "Route not found."}
    try:
        validate_route_contract(route, m3, collateral)
    except FreightContractValidationError as exc:
        return 400, {"detail": str(exc)}
    cost = route_cost_isk(route, m3, collateral)
    return EveFreightRouteCostResponse(route_id=route.id, cost=cost)

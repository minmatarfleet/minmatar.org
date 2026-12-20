"""DELETE /manage/routes/{id} - remove a route made in error."""

from django.db import transaction

from app.errors import ErrorResponse
from audit.helpers import record_change
from authentication import AuthBearer
from freight.endpoints.manage.common import can_manage, forbidden
from freight.helpers.changelog import log_event
from freight.models import EveFreightRoute, FreightChangeLog, FreightContract

PATH = "/manage/routes/{route_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Remove a freight route made in error",
    "auth": AuthBearer(),
    "response": {
        204: None,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
}


def route_refusal(route: EveFreightRoute):
    """Why this route can't be removed, or ``None`` when it can.

    Only a retired route nobody has used: a freight contract on its lane,
    or a discount code naming it, keeps it for the record.
    """
    if route.active:
        return "Retire the route first; only an inactive route is removed."
    used = False
    if route.origin_location and route.destination_location:
        used = FreightContract.objects.filter(
            start_location_id=route.origin_location.location_id,
            end_location_id=route.destination_location.location_id,
        ).exists()
    if used or route.discount_codes.exists():
        return (
            "This route has been used by contracts or discount codes. "
            "Keep it retired instead of removing it."
        )
    return None


def delete_manage_route(request, route_id: int):
    if not can_manage(request.user):
        return forbidden()
    route = (
        EveFreightRoute.objects.select_related(
            "origin_location", "destination_location"
        )
        .filter(pk=route_id)
        .first()
    )
    if route is None:
        return 404, ErrorResponse.new("Route not found")
    refusal = route_refusal(route)
    if refusal:
        return 409, ErrorResponse.new(refusal)
    label = str(route)
    with transaction.atomic():
        route.delete()
        log_event(
            request.user,
            FreightChangeLog.Target.ROUTE,
            label,
            FreightChangeLog.Action.DELETED,
            target_id=route_id,
        )
        record_change(request.user, f"Freight route removed: {label}")
    return 204, None

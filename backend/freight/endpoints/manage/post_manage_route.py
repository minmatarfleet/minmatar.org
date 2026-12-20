"""POST /manage/routes - add a route."""

from django.core.exceptions import ValidationError
from django.db import transaction

from audit.helpers import record_change
from authentication import AuthBearer
from app.errors import ErrorResponse
from eveonline.models import EveLocation
from freight.endpoints.manage.common import (
    FIELDS,
    ManageRoute,
    RouteCreateRequest,
    can_manage,
    forbidden,
    route_schema,
)
from freight.helpers.changelog import log_event
from freight.models import (
    EveFreightRoute,
    FreightChangeLog,
    FreightSettings,
)

PATH = "/manage/routes"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Add a freight route",
    "auth": AuthBearer(),
    "response": {
        200: ManageRoute,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_manage_route(request, payload: RouteCreateRequest):
    if not can_manage(request.user):
        return forbidden()
    origin = EveLocation.objects.filter(
        location_id=payload.origin_location_id
    ).first()
    destination = EveLocation.objects.filter(
        location_id=payload.destination_location_id
    ).first()
    if origin is None or destination is None:
        return 404, ErrorResponse.new("Location not found")
    if origin.pk == destination.pk:
        return 400, ErrorResponse.new("Origin and destination must differ")
    if payload.route_type not in EveFreightRoute.RouteType.values:
        return 400, ErrorResponse.new("Unknown route type")
    route = EveFreightRoute(
        origin_location=origin,
        destination_location=destination,
        **_values(payload),
    )
    try:
        route.full_clean()
    except ValidationError as error:
        return 400, ErrorResponse.new("; ".join(error.messages))
    with transaction.atomic():
        route.save()
        _record_added(request.user, route)
        if payload.add_return:
            _add_return(request.user, route)
    return 200, route_schema(route)


# Left out of the request, these start at the chiefs' service settings.
NULLABLE_DEFAULTS = frozenset({"max_m3", "max_collateral"})
DEFAULTED = {
    "max_m3": "default_max_m3",
    "max_collateral": "default_max_collateral",
    "expiration_days": "default_expiration_days",
    "days_to_complete": "default_days_to_complete",
}


def _values(payload: RouteCreateRequest) -> dict:
    values = {field: getattr(payload, field) for field in FIELDS}
    sent = payload.model_fields_set
    settings = None
    for field, default in DEFAULTED.items():
        if field in sent and getattr(payload, field) is not None:
            continue
        if field in sent and field in NULLABLE_DEFAULTS:
            continue  # An empty box: no limit.
        settings = settings or FreightSettings.load()
        values[field] = getattr(settings, default)
    return values


def _record_added(user, route: EveFreightRoute) -> None:
    record_change(user, f"Freight route added: {route}")
    log_event(
        user,
        FreightChangeLog.Target.ROUTE,
        str(route),
        FreightChangeLog.Action.CREATED,
        target_id=route.pk,
    )


def _add_return(user, route: EveFreightRoute) -> None:
    """The same route the other way, unless that lane already has one."""
    exists = EveFreightRoute.objects.filter(
        origin_location=route.destination_location,
        destination_location=route.origin_location,
    ).exists()
    if exists:
        return
    reverse = EveFreightRoute(
        origin_location=route.destination_location,
        destination_location=route.origin_location,
        **{field: getattr(route, field) for field in FIELDS},
    )
    try:
        reverse.full_clean()
    except ValidationError:
        return
    reverse.save()
    _record_added(user, reverse)

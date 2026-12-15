"""POST /manage/service-corporations - add a corporation by name or ticker."""

from django.db.models import Q

from audit.helpers import record_change
from authentication import AuthBearer
from app.errors import ErrorResponse
from eveonline.models import EveCorporation
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    AddServiceCorporationRequest,
    ServiceCorporation,
    service_corporation_schema,
)
from freight.models import FreightServiceCorporation

PATH = "/manage/service-corporations"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Give a corporation corporation service",
    "auth": AuthBearer(),
    "response": {
        200: ServiceCorporation,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_manage_service_corporation(
    request, payload: AddServiceCorporationRequest
):
    if not can_manage(request.user):
        return forbidden()
    text = payload.name.strip()
    corporation = (
        EveCorporation.objects.filter(
            Q(name__iexact=text) | Q(ticker__iexact=text), tracked=True
        )
        .order_by("corporation_id")
        .first()
    )
    if corporation is None:
        return 404, ErrorResponse.new("No corporation has that name or ticker")
    row, created = FreightServiceCorporation.objects.get_or_create(
        corporation_id=corporation.corporation_id,
        defaults={
            "name": corporation.name,
            "ticker": corporation.ticker or "",
            "added_by": request.user,
        },
    )
    if created:
        record_change(
            request.user, f"Freight corporation service added: {row.name}"
        )
    return 200, service_corporation_schema(row)

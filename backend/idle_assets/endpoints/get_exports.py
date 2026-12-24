from django.db.models import Count

from app.errors import ErrorResponse
from authentication import AuthBearer
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.endpoints.export_rows import summary
from idle_assets.endpoints.schemas import ExportsResponse, ExportStation
from idle_assets.helpers.access import denied
from idle_assets.helpers.exports import (
    is_hauler,
    offers_of,
    offer_sales,
    station_totals,
)
from idle_assets.helpers.places import places
from industry.helpers.plan_costing import DEFAULT_SALES_TAX_RATE

PATH = "/exports"
ROUTE_SPEC = {
    "response": {
        200: ExportsResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "What stations hold in total that nobody flies",
}


def get_exports(request):
    refused = denied(request.user)
    if refused:
        return refused
    if not is_hauler(request.user):
        return 404, NOT_FOUND
    offers = list(
        offers_of(request.user).annotate(asked=Count("invites", distinct=True))
    )
    sales = offer_sales(offers)
    found = places({offer.location_id for offer in offers})
    return ExportsResponse(
        stations=[
            ExportStation(
                location_id=row.place.location_id,
                system_name=row.place.system_name,
                security=row.security,
                station=row.place.station,
                pilots=row.pilots,
                m3=row.m3,
                worth=row.worth,
            )
            for row in station_totals(request.user)
        ],
        offers=[
            summary(
                offer,
                found[offer.location_id],
                offer.asked,
                sales.get(offer.pk, []),
            )
            for offer in offers
        ],
        sales_tax=DEFAULT_SALES_TAX_RATE * 100,
    )

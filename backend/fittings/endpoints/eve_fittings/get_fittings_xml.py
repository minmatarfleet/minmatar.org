"""GET xml - the fits as one file that pyfa and the EVE client import."""

from django.http import HttpResponse
from ninja import Query

from app.errors import ErrorResponse
from fittings.helpers.fitting_xml import fittings_xml
from fittings.models import EveFitting

PATH = "xml"
METHOD = "get"
ROUTE_SPEC = {
    "description": (
        "Download fits in EVE's fitting XML, each refit as its own entry. "
        "Without ids, every fit. Structures are left out."
    ),
    "response": {200: None, 404: ErrorResponse},
}


def get_fittings_xml(request, ids: list[int] = Query(default=[])):
    fittings = EveFitting.objects.prefetch_related("refits").order_by("name")
    if ids:
        fittings = fittings.filter(id__in=ids)
    xml = fittings_xml(fittings)
    if xml is None:
        return 404, ErrorResponse(detail="No fits to download")
    response = HttpResponse(xml, content_type="application/xml; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="fittings.xml"'
    return response

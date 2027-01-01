"""GET \"\" - list all ship fittings with refits."""

from typing import List

from fittings.endpoints.eve_fittings.schemas import FittingResponse
from fittings.endpoints.eve_fittings.serialization import make_fitting_response
from fittings.helpers.doctrine_variants import hulls_through_navy_gate
from fittings.models import EveFitting

PATH = ""
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: List[FittingResponse]},
}


def get_fittings(request):
    fittings = list(EveFitting.objects.prefetch_related("refits", "tags"))
    through_gate = hulls_through_navy_gate(f.ship_id for f in fittings)
    response = []
    for fitting in fittings:
        fitting_response = make_fitting_response(fitting)
        fitting_response.navy_gate = fitting.ship_id in through_gate
        response.append(fitting_response)
    return response

"""GET \"\" - list doctrines with fittings by role."""

from typing import List

from authentication import AuthLenient
from fittings.endpoints.doctrines.get_doctrine import (
    PREFETCH,
    make_doctrine_responses,
)
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.models import EveDoctrine

PATH = ""
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthLenient(),
    "response": {200: List[DoctrineResponse]},
}


def get_doctrines(request):
    # The default manager hides soft-deleted doctrines.
    return make_doctrine_responses(
        EveDoctrine.objects.prefetch_related(*PREFETCH), request.user
    )

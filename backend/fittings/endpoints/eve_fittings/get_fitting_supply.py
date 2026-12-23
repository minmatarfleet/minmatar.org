"""GET /{fitting_id}/supply - where the fit is for sale, and from how much."""

from typing import List, Literal

from pydantic import BaseModel

from app.errors import ErrorResponse
from authentication import AuthLenient
from fittings.models import EveFitting

PATH = "{int:fitting_id}/supply"
METHOD = "get"


class FittingSupplyPlace(BaseModel):
    location_id: int
    name: str
    kind: Literal["home", "deployed"]
    # Contracts outstanding, and the lowest price in ISK.
    for_sale: int
    lowest_price: float | None = None


ROUTE_SPEC = {
    "auth": AuthLenient(),
    "response": {200: List[FittingSupplyPlace], 404: ErrorResponse},
    "summary": "Where a fitting is for sale",
    "description": (
        "Contracts for the fitting in the home staging, and in the "
        "deployments the viewer may know about."
    ),
}


def get_fitting_supply(request, fitting_id: int):
    # Imported here: market imports fittings models at load.
    from fittings.helpers.fitting_supply import (  # pylint: disable=import-outside-toplevel
        fitting_supply,
    )

    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, ErrorResponse(detail=f"Fitting not found: {fitting_id}")
    return fitting_supply(fitting, request.user)

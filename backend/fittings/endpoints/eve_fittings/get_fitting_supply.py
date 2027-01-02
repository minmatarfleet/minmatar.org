"""GET /{fitting_id}/supply - where the fit is for sale, and from how much."""

from typing import List, Literal

from pydantic import BaseModel

from app.errors import ErrorResponse
from authentication import AuthLenient
from fittings.models import EveFitting

PATH = "{int:fitting_id}/supply"
METHOD = "get"


class FittingOffer(BaseModel):
    for_sale: int
    # In ISK. None when there is nothing for sale.
    lowest_price: float | None = None


class FittingSupplyPlace(BaseModel):
    location_id: int
    name: str
    kind: Literal["home", "deployed"]
    # Contracts up now. None for a viewer who may not see contracts.
    contracts: FittingOffer | None = None
    # Complete ships the sell orders could build: hull, modules and drones.
    # None when we don't track the market there.
    market: FittingOffer | None = None


ROUTE_SPEC = {
    "auth": AuthLenient(),
    "response": {200: List[FittingSupplyPlace], 404: ErrorResponse},
    "summary": "Where a fitting is for sale",
    "description": (
        "Contracts for the fitting, for viewers with market.contracts.view, "
        "and how many complete ships the sell orders could build, in the "
        "home staging and in the deployments the viewer may know about. "
        "Contracts priced at 0 or far too high aren't counted."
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

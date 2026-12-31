"""GET /market/restock/contracts"""

from ninja import Router, Schema
from ninja.errors import HttpError

from app.errors import ErrorResponse
from authentication import AuthLenient
from market.endpoints.contracts_only import contracts_only
from market.helpers.restock import restock_contracts, restock_location

router = Router(tags=["Market"])


class RestockFit(Schema):
    fitting_id: int
    fitting_name: str
    ship_id: int
    sold_30d: int


class RestockContractsResponse(Schema):
    location_id: int
    location_name: str
    fits: list[RestockFit]


@router.get(
    "/restock/contracts",
    description=(
        "Fits we want on contract that have none up, with how many sold in "
        "30 days. Without location_id: the first market-active location."
    ),
    auth=AuthLenient(),
    response={200: RestockContractsResponse, 403: ErrorResponse},
)
@contracts_only
def get_restock_contracts(request, location_id: int | None = None):
    location = restock_location(location_id)
    if location is None:
        raise HttpError(404, "Location not found or not market-active")
    return restock_contracts(location)

"""POST /locations/{id}/tax-requests - suggest a structure's taxes."""

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from structures import locations as svc
from structures import tax_requests

from .schemas import LocationTaxRequestBody, LocationTaxRequestRow

router = Router(tags=["Structure browser"])


@router.post(
    "/{int:location_id}/tax-requests",
    auth=AuthBearer(),
    response={
        201: LocationTaxRequestRow,
        400: ErrorResponse,
        404: ErrorResponse,
    },
    description=(
        "Suggest a structure's taxes or its system's faction warfare bonus. "
        "Any signed-in pilot who can see the structure may; a manager "
        "approves or declines it."
    ),
)
def post_tax_request(
    request, location_id: int, payload: LocationTaxRequestBody
):
    location = (
        svc.visible_locations(request.user)
        .filter(location_id=location_id)
        .first()
    )
    if location is None:
        return 404, {"detail": "Location not found."}
    values = payload.dict(include=set(tax_requests.FIELDS))
    try:
        row = tax_requests.submit(request.user, location, values, payload.note)
    except tax_requests.TaxRequestError as error:
        return 400, {"detail": str(error)}
    return 201, tax_requests.one(row.id)

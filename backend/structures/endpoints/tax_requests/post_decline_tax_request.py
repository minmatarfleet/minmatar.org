"""POST /locations/tax-requests/{id}/decline - decline a suggested tax change."""

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from structures import locations as svc
from structures import tax_requests
from structures.models import LocationTaxRequest

from .schemas import LocationTaxRequestRow

router = Router(tags=["Structure browser"])


@router.post(
    "/tax-requests/{int:request_id}/decline",
    auth=AuthBearer(),
    response={
        200: LocationTaxRequestRow,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def post_decline_tax_request(request, request_id: int):
    if not svc.can_manage(request.user):
        return 403, {"detail": "You can't manage locations."}
    try:
        tax_requests.decline(request_id, request.user)
    except LocationTaxRequest.DoesNotExist:
        return 404, {"detail": "Tax change not found."}
    except tax_requests.TaxRequestError as error:
        return 400, {"detail": str(error)}
    return tax_requests.one(request_id)

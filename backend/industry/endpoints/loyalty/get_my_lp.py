"""GET /my-lp - LP on each of the signed-in pilot's characters."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.loyalty.schemas import LoyaltyCharacterLpResponse
from industry.helpers.character_lp import characters_lp
from industry.models import IndustryLoyaltyPoint

PATH = "/my-lp"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "One currency's LP on each of the pilot's characters",
    "auth": AuthBearer(),
    "response": {
        200: List[LoyaltyCharacterLpResponse],
        404: ErrorResponse,
    },
}


def get_my_lp(request, loyalty_point_id: int):
    currency = IndustryLoyaltyPoint.objects.filter(
        pk=loyalty_point_id, is_active=True
    ).first()
    if currency is None:
        return 404, ErrorResponse(detail="Loyalty point currency not found.")
    return 200, [
        LoyaltyCharacterLpResponse(
            character_id=row.character_id,
            character_name=row.character_name,
            lp=row.lp,
            needs_access=row.needs_access,
        )
        for row in characters_lp(request.user, int(currency.corporation_id))
    ]

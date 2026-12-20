"""GET /invention/{type_id}/quote - the cheapest way to invent copies for a lot."""

import hashlib
from typing import Optional

from app.cache import cache_get, cache_set
from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from industry.endpoints.planner.schemas import PlanInventionSchema
from industry.helpers.facility_profiles import facility_exists
from industry.helpers.invention import InventionSkills
from industry.helpers.invention_planner import (
    InventionRequest,
    invention_to_dict,
    is_invented_product,
    quote_invention,
)

# A lot beyond this is not a build; the quote's cost grows with it.
MAX_QUOTE_QUANTITY = 10_000
QUOTE_CACHE_SECONDS = 60

PATH = "invention/{int:type_id}/quote"
METHOD = "get"
ROUTE_SPEC = {
    "throttle": [CallerRateThrottle("30/m", scope="invention-quote")],
    "summary": (
        "Quote invention for a T2/T3 product at a freeport: chance, copies, "
        "expected and buy-list attempts, cost per unit, and the alternatives"
    ),
    "response": {
        200: PlanInventionSchema,
        400: ErrorResponse,
        404: ErrorResponse,
        502: ErrorResponse,
    },
}


def get_invention_quote(
    request,
    type_id: int,
    quantity: int = 1,
    facility_key: str = "amamake",
    decryptor: str = "auto",
    source_type_id: Optional[int] = None,
    science_1: int = 5,
    science_2: int = 5,
    encryption: int = 4,
):
    if not is_invented_product(type_id):
        return 404, ErrorResponse(detail=f"Type {type_id} is not invented")
    key = facility_key.lower().strip()
    if not facility_exists(key):
        return 400, ErrorResponse(detail=f"Unknown facility {facility_key!r}")
    if quantity < 1 or quantity > MAX_QUOTE_QUANTITY:
        return 400, ErrorResponse(
            detail=f"quantity must be 1 to {MAX_QUOTE_QUANTITY}"
        )
    if any(
        level < 0 or level > 5 for level in (science_1, science_2, encryption)
    ):
        return 400, ErrorResponse(detail="invention skill levels must be 0-5")
    invention_request = InventionRequest(
        decryptor=(decryptor or "auto").strip().lower(),
        source_type_id=source_type_id,
        skills=InventionSkills(
            science_1=science_1, science_2=science_2, encryption=encryption
        ),
    )
    cache_key = (
        "invention-quote:"
        + hashlib.sha256(
            repr(
                (
                    type_id,
                    quantity,
                    key,
                    invention_request.decryptor,
                    source_type_id,
                    science_1,
                    science_2,
                    encryption,
                )
            ).encode()
        ).hexdigest()
    )
    cached = cache_get(cache_key)
    if cached is not None:
        return 200, cached
    try:
        choice = quote_invention(type_id, quantity, key, invention_request)
    except (ValueError, OverflowError) as exc:
        msg = str(exc)
        if "cost index" in msg.lower() or "esi" in msg.lower():
            return 502, ErrorResponse(detail=msg)
        return 400, ErrorResponse(detail=msg)
    result = invention_to_dict(choice)
    cache_set(cache_key, result, QUOTE_CACHE_SECONDS)
    return 200, result

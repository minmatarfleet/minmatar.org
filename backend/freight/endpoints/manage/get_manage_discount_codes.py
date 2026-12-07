"""GET /manage/discount-codes - every code, newest first."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.discount_common import (
    DiscountCode,
    code_schema,
    codes_with_counts,
    user_names,
)

PATH = "/manage/discount-codes"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Freight discount codes",
    "auth": AuthBearer(),
    "response": {200: List[DiscountCode], 403: ErrorResponse},
}


def get_manage_discount_codes(request):
    if not can_manage(request.user):
        return forbidden()
    rows = list(
        codes_with_counts()
        .select_related("created_by")
        .order_by("-created_at", "-pk")
    )
    names = user_names([row.created_by for row in rows])
    return 200, [code_schema(row, names) for row in rows]

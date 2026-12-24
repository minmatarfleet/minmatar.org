"""POST /manage/discount-codes - make a code."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from app.errors import ErrorResponse
from audit.helpers import record_change
from authentication import AuthBearer
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.discount_common import (
    DiscountCode,
    DiscountCodeCreate,
    one_code_schema,
)
from freight.helpers.discounts import (
    CODE_PATTERN,
    RESERVED_CODES,
    eve_date,
    normalize,
)
from freight.models import (
    EveFreightRoute,
    FreightDiscountCode,
    FreightDiscountCodeEvent,
)

PATH = "/manage/discount-codes"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Make a freight discount code",
    "auth": AuthBearer(),
    "response": {200: DiscountCode, 400: ErrorResponse, 403: ErrorResponse},
}


def _refusal(code: str, payload: DiscountCodeCreate, routes) -> str:
    if not CODE_PATTERN.fullmatch(code):
        return "Use 4 to 20 letters and numbers, with no spaces."
    if code in RESERVED_CODES:
        return f"{code} already means something in a contract's description."
    if payload.last_day < eve_date(timezone.now()):
        return "The last day can't be in the past."
    if not payload.all_routes and not payload.route_ids:
        return "Pick at least one route."
    if not payload.all_routes and len(routes) != len(set(payload.route_ids)):
        return "One of those routes no longer exists."
    if FreightDiscountCode.objects.filter(code=code).exists():
        return f"{code} is already used. Codes are never reused."
    return ""


def post_manage_discount_code(request, payload: DiscountCodeCreate):
    if not can_manage(request.user):
        return forbidden()
    code = normalize(payload.code)
    routes = (
        []
        if payload.all_routes
        else list(EveFreightRoute.objects.filter(pk__in=payload.route_ids))
    )
    refusal = _refusal(code, payload, routes)
    if refusal:
        return 400, ErrorResponse.new(refusal)
    try:
        with transaction.atomic():
            row = FreightDiscountCode.objects.create(
                code=code,
                percent=payload.percent,
                last_day=payload.last_day,
                all_routes=payload.all_routes,
                created_by=request.user,
            )
            row.routes.set(routes)
            FreightDiscountCodeEvent.objects.create(
                code=row,
                action=FreightDiscountCodeEvent.Action.CREATED,
                user=request.user,
                new_last_day=row.last_day,
            )
    except IntegrityError:
        # Two chiefs submitted the same code at once.
        return 400, ErrorResponse.new(
            f"{code} is already used. Codes are never reused."
        )
    record_change(
        request.user,
        f"Freight discount code added: {code} ({row.percent}% off)",
        screen="freight_routes",
    )
    return 200, one_code_schema(row.pk)

"""PATCH /manage/discount-codes/{code_id} - switch it or move its last day."""

from django.db import transaction
from django.utils import timezone

from app.errors import ErrorResponse
from audit.helpers import record_change
from authentication import AuthBearer
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.discount_common import (
    DiscountCode,
    DiscountCodePatch,
    one_code_schema,
)
from freight.helpers.discounts import eve_date
from freight.models import FreightDiscountCode, FreightDiscountCodeEvent

PATH = "/manage/discount-codes/{code_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Switch a discount code on or off, or move its last day",
    "auth": AuthBearer(),
    "response": {
        200: DiscountCode,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}

Action = FreightDiscountCodeEvent.Action


def patch_manage_discount_code(
    request, code_id: int, payload: DiscountCodePatch
):
    if not can_manage(request.user):
        return forbidden()
    changes = []
    with transaction.atomic():
        row = (
            FreightDiscountCode.objects.select_for_update()
            .filter(pk=code_id)
            .first()
        )
        if row is None:
            return 404, ErrorResponse.new("Discount code not found")
        new_day = payload.last_day
        if new_day is not None and new_day != row.last_day:
            if new_day < eve_date(timezone.now()):
                return 400, ErrorResponse.new(
                    "The last day can't be in the past."
                )
            FreightDiscountCodeEvent.objects.create(
                code=row,
                action=Action.LAST_DAY,
                user=request.user,
                old_last_day=row.last_day,
                new_last_day=new_day,
            )
            row.last_day = new_day
            changes.append(f"last day {new_day.isoformat()}")
        if payload.active is not None and payload.active != row.active:
            row.active = payload.active
            FreightDiscountCodeEvent.objects.create(
                code=row,
                action=Action.ENABLED if row.active else Action.DISABLED,
                user=request.user,
            )
            changes.append("switched on" if row.active else "switched off")
        if changes:
            row.save(update_fields=["active", "last_day"])
    if changes:
        record_change(
            request.user,
            f"Freight discount code {row.code}: {', '.join(changes)}",
            screen="freight_routes",
        )
    return 200, one_code_schema(row.pk)

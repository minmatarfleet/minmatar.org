"""POST /{order_id}/cancel - an order manager cancels any order."""

import logging

from django.db import transaction
from ninja import Schema
from pydantic import Field

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters import user_primary_character
from groups.helpers.feature_access import can_use_feature
from industry.helpers.notifications import (
    emit_order_cancelled,
    order_cancel_audience,
)
from industry.models import IndustryManageAudit, IndustryOrder

logger = logging.getLogger(__name__)

ORDER_MANAGE_FEATURE = "industry.order.manage"


class CancelOrderRequest(Schema):
    reason: str = Field(min_length=10, max_length=500)


PATH = "{int:order_id}/cancel"
METHOD = "post"
ROUTE_SPEC = {
    "summary": (
        "Cancel an industry order with a reason. Order managers only; "
        "the owner and every claimer are told."
    ),
    "auth": AuthBearer(),
    "response": {
        204: None,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def _canceller_name(user) -> str:
    primary = user_primary_character(user)
    return primary.character_name if primary else user.username


def post_order_cancel(request, order_id: int, payload: CancelOrderRequest):
    user = request.user
    if not (user.is_superuser or can_use_feature(user, ORDER_MANAGE_FEATURE)):
        return 403, ErrorResponse(
            detail="Only order managers can cancel other pilots' orders."
        )
    reason = payload.reason.strip()
    if not 10 <= len(reason) <= 500:
        return 400, ErrorResponse(
            detail="Give a reason of 10 to 500 characters."
        )
    order = (
        IndustryOrder.objects.filter(pk=order_id)
        .select_related("character")
        .first()
    )
    if order is None:
        return 404, ErrorResponse(detail=f"Order {order_id} not found.")

    audience = order_cancel_audience(order)
    audience.discard(user.id)
    short_code = order.public_short_code or ""
    owner_user_id = order.character.user_id if order.character else None
    items = [
        f"{item.quantity}x {item.eve_type.name}"
        for item in order.items.select_related("eve_type")
    ]
    with transaction.atomic():
        IndustryManageAudit.objects.create(
            user=user,
            action=IndustryManageAudit.Action.ORDER_CANCELLED,
            target_id=str(order_id),
            reason=reason,
            changes={
                "public_short_code": short_code,
                "owner_user_id": owner_user_id,
                "notified_user_ids": sorted(audience),
                "items": items[:50],
            },
        )
        order.delete()
    try:
        emit_order_cancelled(
            order_id=order_id,
            public_short_code=short_code,
            user_ids=audience,
            reason=reason,
            cancelled_by=_canceller_name(user),
        )
    except Exception:  # pylint: disable=broad-except
        # The order is gone and audited; a failed ping must not undo that.
        logger.exception("Order %s cancelled; notifying failed", order_id)
    return 204, None

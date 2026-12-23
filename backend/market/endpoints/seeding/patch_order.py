"""PATCH /market/seeding/orders/{order_id}"""

from typing import Literal

from ninja import Router, Schema

from authentication import AuthBearer
from market.endpoints.seeding.schemas import Haul
from market.helpers.seeding.orders import (
    close_seeding_order,
    set_seeding_haul,
)

router = Router(tags=["Market"])


class PatchSeedingOrderRequest(Schema):
    haul: Haul | None = None
    # Listed on the market, or not bringing it after all.
    status: Literal["listed", "cancelled"] | None = None


@router.patch(
    "/seeding/orders/{int:order_id}",
    description="Change how the pilot's own order gets there, or close it.",
    auth=AuthBearer(),
    response={204: None},
)
def patch_seeding_order(
    request, order_id: int, payload: PatchSeedingOrderRequest
):
    if payload.haul is not None:
        set_seeding_haul(order_id, request.user, payload.haul)
    if payload.status is not None:
        close_seeding_order(order_id, request.user, payload.status)
    return 204, None

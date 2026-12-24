"""POST /fitting-buy-orders — create a fitting buy order with optional lines."""

from ninja import Schema
from pydantic import Field

from app.errors import ErrorResponse
from app.limits import MAX_FITTING_CHARS, MAX_NOTE_CHARS
from authentication import AuthBearer
from fittings.models import EveFitting
from groups.helpers.feature_access import require_feature
from market.helpers.fitting_buy_create import create_fitting_buy_order
from market.helpers.fitting_buy_custom import resolve_custom_fit
from market.helpers.fitting_buy_serialize import (
    FittingBuyOrderDetailSchema,
    serialize_order_detail,
)

MAX_CUSTOM_FITS = 10

PATH = "/fitting-buy-orders"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        201: FittingBuyOrderDetailSchema,
        400: ErrorResponse,
        401: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Create a fitting buy order",
    "description": (
        "Alliance and associate members only "
        "(market.fitting_buy_orders.create); anyone else gets 403."
    ),
}


class CreateFittingBuyLineRequest(Schema):
    fitting_id: int
    quantity: int = 1


class CreateCustomFitLineRequest(Schema):
    """A fit pasted as EFT. It stays on this order: no site fitting."""

    eft: str = Field(max_length=MAX_FITTING_CHARS)
    quantity: int = 1


class CreateFittingBuyOrderRequest(Schema):
    notes: str = Field(default="", max_length=MAX_NOTE_CHARS)
    include_hull: bool = False
    lines: list[CreateFittingBuyLineRequest] = []
    custom_fits: list[CreateCustomFitLineRequest] = []


def post_fitting_buy_order(request, payload: CreateFittingBuyOrderRequest):
    denied = require_feature(request.user, "market.fitting_buy_orders.create")
    if denied:
        return denied
    if not payload.lines and not payload.custom_fits:
        return 400, ErrorResponse(
            detail="Add at least one fitting before creating an order."
        )

    fitting_ids = [row.fitting_id for row in payload.lines]
    fittings = {f.id: f for f in EveFitting.objects.filter(id__in=fitting_ids)}
    missing = [fid for fid in fitting_ids if fid not in fittings]
    if missing:
        return 404, ErrorResponse(detail=f"Fitting not found: {missing[0]}")

    for row in [*payload.lines, *payload.custom_fits]:
        if row.quantity < 1:
            return 400, ErrorResponse(detail="Quantity must be at least 1.")

    if len(payload.custom_fits) > MAX_CUSTOM_FITS:
        return 400, ErrorResponse(
            detail=f"Paste at most {MAX_CUSTOM_FITS} fits per order."
        )
    custom_fits = []
    for row in payload.custom_fits:
        fit = resolve_custom_fit(row.eft)
        if not fit.ok:
            return 400, ErrorResponse(detail=fit.error)
        custom_fits.append((fit, row.quantity))

    order = create_fitting_buy_order(
        request.user,
        fittings=[
            (fittings[row.fitting_id], row.quantity) for row in payload.lines
        ],
        custom_fits=custom_fits,
        notes=payload.notes,
        include_hull=payload.include_hull,
    )
    return 201, serialize_order_detail(order, request.user)

"""POST "" - create a new industry order."""

import logging

from django.db import IntegrityError, transaction

from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter
from eveuniverse.models import EveType

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.helpers import resolve_attachable_campaign
from groups.helpers.feature_access import feature_denied_body
from industry.endpoints.orders.schemas import (
    CreateOrderRequest,
    CreateOrderResponse,
)
from industry.helpers.order_submit import (
    MAX_ORDER_LINE_QUANTITY,
    MAX_ORDER_MARGIN_PERCENT,
    ORDER_SUBMIT_FEATURE,
    resolve_staging_location,
    user_can_submit_orders,
    user_must_submit_produced_only,
    validate_needed_by,
    validate_owned_delivery_entity,
    validate_produced_catalog_items,
)
from industry.helpers import order_fits, order_pricing
from industry.helpers.public_short_code import (
    pick_unique_public_short_code_among_actives,
)
from industry.models import IndustryOrder, IndustryOrderItem
from industry.tasks import (
    compute_order_profit_breakdown_task,
    emit_order_created_notification,
)

logger = logging.getLogger(__name__)

PATH = ""
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Create a new industry order for the authenticated user's character",
    "auth": AuthBearer(),
    "description": (
        "Send `idempotency_key` to make the create safe to repeat: a second "
        "create with the same key from the same user makes no new order and "
        "answers 200 with the first one. Without a key every create makes "
        "an order (201)."
    ),
    "response": {
        200: CreateOrderResponse,
        201: CreateOrderResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        500: ErrorResponse,
    },
}


def _resolve_order_character(request, payload: CreateOrderRequest):
    if payload.character_id is not None:
        character = EveCharacter.objects.filter(
            character_id=payload.character_id, user=request.user
        ).first()
        if not character:
            return None, (
                403,
                ErrorResponse(
                    detail="You may only create orders for your own characters."
                ),
            )
        return character, None
    character = user_primary_character(request.user)
    if not character:
        return None, (
            400,
            ErrorResponse(
                detail="No character specified and no primary character set."
            ),
        )
    return character, None


def _resolve_order_location(payload: CreateOrderRequest):
    location, detail = resolve_staging_location(payload.location_id)
    if detail:
        status = 404 if "not found" in detail.lower() else 400
        return None, (status, ErrorResponse(detail=detail))
    return location, None


def _line_bounds_error(item) -> str | None:
    """Why one order line is out of range, or None when it is fine."""
    type_id = item.eve_type_id
    if item.quantity < 1:
        return f"Quantity must be positive for type_id {type_id}."
    if item.quantity > MAX_ORDER_LINE_QUANTITY:
        return (
            f"Quantity can't be more than {MAX_ORDER_LINE_QUANTITY:,} "
            f"for type_id {type_id}."
        )
    if item.self_assign_maximum is not None and not (
        1 <= item.self_assign_maximum <= MAX_ORDER_LINE_QUANTITY
    ):
        return (
            f"self_assign_maximum must be between 1 and "
            f"{MAX_ORDER_LINE_QUANTITY:,} for type_id {type_id}."
        )
    if item.margin_percent is not None and not (
        0 <= item.margin_percent <= MAX_ORDER_MARGIN_PERCENT
    ):
        return (
            f"Margin must be between 0% and {MAX_ORDER_MARGIN_PERCENT:,}% "
            f"for type_id {type_id}."
        )
    return None


def _validate_items_and_eve_types(payload: CreateOrderRequest):
    if not payload.items:
        return None, (
            400,
            ErrorResponse(detail="At least one order item is required."),
        )
    type_ids = [item.eve_type_id for item in payload.items]
    if len(type_ids) != len(set(type_ids)):
        return None, (
            400,
            ErrorResponse(detail="Duplicate eve_type_id in items."),
        )
    for item in payload.items:
        detail = _line_bounds_error(item)
        if detail:
            return None, (400, ErrorResponse(detail=detail))
    eve_types = {t.id: t for t in EveType.objects.filter(id__in=type_ids)}
    missing = [tid for tid in type_ids if tid not in eve_types]
    if missing:
        return None, (
            404,
            ErrorResponse(
                detail=f"Eve type(s) not found: {', '.join(map(str, missing))}."
            ),
        )
    return eve_types, None


def _idempotency_key(payload: CreateOrderRequest) -> str | None:
    return (payload.idempotency_key or "").strip() or None


def _existing_order_for_key(user, key: str | None):
    if key is None:
        return None
    return IndustryOrder.objects.filter(
        created_by=user, idempotency_key=key
    ).first()


def _replayed_order_response(order):
    return 200, CreateOrderResponse(
        order_id=order.pk,
        public_short_code=order.public_short_code,
    )


def _create_order(
    payload: CreateOrderRequest,
    character,
    location,
    contract_to: str,
    campaign,
    user,
):
    order = IndustryOrder.objects.create(
        created_by=user,
        idempotency_key=_idempotency_key(payload),
        needed_by=payload.needed_by,
        character=character,
        location=location,
        contract_to=contract_to,
        campaign=campaign,
        public_short_code=pick_unique_public_short_code_among_actives(),
    )
    return order, None


def _validate_fittings(payload: CreateOrderRequest):
    """
    ``{type_id: EFT}`` for each line with "Fitting included" ticked. The
    fit's hull must be the line's item; what is fitted is not checked
    against the produced-only list, because the builder buys it.
    """
    fittings = {}
    for item in payload.items:
        if not (item.fit_eft or "").strip():
            continue
        fitting = order_fits.check_fitting(item.fit_eft, item.eve_type_id)
        if not fitting.ok:
            return None, (
                400,
                ErrorResponse(
                    detail=f"Fitting for type_id {item.eve_type_id}: {fitting.error}"
                ),
            )
        fittings[item.eve_type_id] = fitting.eft
    return fittings, None


def _validate_produced_only_items(user, eve_types: dict):
    if not user_must_submit_produced_only(user):
        return None
    invalid = validate_produced_catalog_items(list(eve_types.keys()))
    if not invalid:
        return None
    return 400, ErrorResponse(
        detail=(
            "Only produced supply-chain catalog items may be ordered. "
            f"Invalid type_id(s): {', '.join(map(str, invalid))}."
        ),
    )


def resolve_create_context(request, payload: CreateOrderRequest):
    """(what the order is made of, None), or (None, the refusal)."""
    if not user_can_submit_orders(request.user):
        return None, (
            403,
            feature_denied_body(request.user, ORDER_SUBMIT_FEATURE),
        )
    character, err = _resolve_order_character(request, payload)
    if err:
        return None, err
    needed_by_err = validate_needed_by(payload.needed_by)
    if needed_by_err:
        return None, (400, ErrorResponse(detail=needed_by_err))
    location, err = _resolve_order_location(payload)
    if err:
        return None, err
    eve_types, err = _validate_items_and_eve_types(payload)
    if err:
        return None, err
    produced_err = _validate_produced_only_items(request.user, eve_types)
    if produced_err:
        return None, produced_err
    fittings, err = _validate_fittings(payload)
    if err:
        return None, err
    contract_to = (payload.contract_to or "").strip()
    delivery_err = validate_owned_delivery_entity(request.user, contract_to)
    if delivery_err:
        return None, (400, ErrorResponse(detail=delivery_err))
    return {
        "character": character,
        "location": location,
        "eve_types": eve_types,
        "fittings": fittings,
        "contract_to": contract_to,
    }, None


def _enqueue_post_create_tasks(order_id: int, user_id: int) -> None:
    try:
        compute_order_profit_breakdown_task.delay(order_id)
    except Exception:  # noqa: BLE001 — never fail order create on planner
        logger.exception(
            "Failed to enqueue profit breakdown for order %s", order_id
        )
    try:
        emit_order_created_notification.delay(order_id, user_id)
    except Exception:  # noqa: BLE001 — never fail order create on notify
        logger.exception(
            "Failed to enqueue new-order notification for order %s", order_id
        )


def _line_target_unit_price(item):
    """Ask price from the line's price basis, or None to keep Jita fallback."""
    if item.price_basis is None:
        return None
    try:
        pricing = order_pricing.line_pricing(item.eve_type_id, item.quantity)
    except Exception:  # noqa: BLE001 — an unpriced line still gets ordered
        logger.exception(
            "Order pricing failed for type %s x%s",
            item.eve_type_id,
            item.quantity,
        )
        return None
    price, _, _ = order_pricing.resolve_unit_price(
        pricing, item.price_basis, item.margin_percent
    )
    return price if price > 0 else None


def post_order(request, payload: CreateOrderRequest):
    context, err = resolve_create_context(request, payload)
    if err:
        return err
    key = _idempotency_key(payload)
    existing = _existing_order_for_key(request.user, key)
    if existing:
        return _replayed_order_response(existing)
    campaign = resolve_attachable_campaign(payload.campaign_id, request.user)
    if isinstance(campaign, tuple):
        return campaign
    eve_types = context["eve_types"]
    fittings = context["fittings"]
    # Price the lines before opening the transaction: pricing can be slow.
    target_prices = {
        item.eve_type_id: _line_target_unit_price(item)
        for item in payload.items
    }
    # The order and its lines land together or not at all, so a failed line
    # never leaves an empty order on the public board. The idempotency key's
    # unique constraint is checked inside it: when a concurrent request with
    # the same key won the race, this one rolls back and answers with its order.
    try:
        with transaction.atomic():
            order, err = _create_order(
                payload,
                context["character"],
                context["location"],
                context["contract_to"],
                campaign,
                request.user,
            )
            if err:
                return err
            for item in payload.items:
                IndustryOrderItem.objects.create(
                    order=order,
                    eve_type=eve_types[item.eve_type_id],
                    quantity=item.quantity,
                    self_assign_maximum=item.self_assign_maximum,
                    target_unit_price=target_prices[item.eve_type_id],
                    fit_eft=fittings.get(item.eve_type_id, ""),
                )
            user_id = request.user.id
            transaction.on_commit(
                lambda: _enqueue_post_create_tasks(order.pk, user_id)
            )
    except IntegrityError:
        existing = _existing_order_for_key(request.user, key)
        if existing is None:
            raise
        return _replayed_order_response(existing)
    return 201, CreateOrderResponse(
        order_id=order.pk,
        public_short_code=order.public_short_code,
    )

"""Atomic order-book sync for a market, with inferred-sales diff."""

from __future__ import annotations

import logging
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from app.locks import single_flight
from eveonline import esi_budget
from eveonline.client import (
    MARKET_ORDER_GROUP,
    EsiClient,
    get_region_market_orders_pages,
)
from eveonline.helpers.universe import ensure_eve_types
from eveonline.models import EveLocation

from market.helpers.inferred_sales import (
    infer_sales_from_snapshots,
    orders_from_db_rows,
    parse_esi_order,
)
from market.helpers.pricing import get_prices_by_type_id
from market.models import (
    EveMarketInferredSale,
    EveMarketItemOrder,
    EveMarketOrderBookSync,
)

logger = logging.getLogger(__name__)

ORDER_BOOK_SYNC_LOCK_TTL = 600
ORDER_BOOK_SYNC_LOCK_PREFIX = "market:order_book_sync:"


def _lock_key(location_id: int) -> str:
    return f"{ORDER_BOOK_SYNC_LOCK_PREFIX}{location_id}"


def fetch_structure_orders_for_location(
    character_id: int, location_id: int
) -> list[dict] | None:
    """
    Fetch all structure market order pages for a location.

    Returns a list of order dicts, or None if the token/request failed.
    """
    client = EsiClient(character_id)
    orders: list[dict] = []
    for page_data in client.get_structure_market_orders_pages(location_id):
        if page_data is None:
            logger.warning(
                "Failed to fetch structure orders for location_id=%s "
                "(invalid token or ESI error)",
                location_id,
            )
            return None
        orders.extend(page_data)
    return orders


def fetch_station_orders(location: EveLocation) -> list[dict] | None:
    """
    An NPC station's orders, out of its region's public order book.

    Returns None if any page failed (half a book would read as sales) or
    ESI's budget is held: the next run reads it.
    """
    if not location.region_id:
        logger.warning(
            "No region for station location_id=%s, skipping its orders",
            location.location_id,
        )
        return None
    if not esi_budget.can_spend(MARKET_ORDER_GROUP):
        return None
    orders: list[dict] = []
    for page_data in get_region_market_orders_pages(location.region_id):
        if page_data is None:
            return None
        orders.extend(
            order
            for order in page_data
            if order.get("location_id") == location.location_id
        )
    return orders


def dedupe_orders(order_dicts: list[dict]) -> list[dict]:
    """The order book with each order_id once, keeping its last copy.

    ESI serves a book page by page, and orders can move between pages while
    we read them, so one order can come back twice. order_id is unique in
    EveMarketItemOrder, so a second copy failed the whole sync.
    """
    by_id: dict = {}
    without_id: list[dict] = []
    for raw in order_dicts:
        order_id = raw.get("order_id") if isinstance(raw, dict) else None
        if order_id is None:
            without_id.append(raw)
        else:
            by_id[order_id] = raw
    if len(by_id) + len(without_id) < len(order_dicts):
        logger.info(
            "Dropped %s duplicate order(s) from the order book",
            len(order_dicts) - len(by_id) - len(without_id),
        )
    return list(by_id.values()) + without_id


def apply_order_book_snapshot(
    location: EveLocation,
    order_dicts: list[dict],
    *,
    now: datetime | None = None,
    baseline_by_type: dict[int, int] | None = None,
) -> tuple[int, int]:
    """
    Diff previous DB orders against the new book, write inferred sales,
    replace the location's order snapshot, and stamp the sync watermark.

    Returns (sales_created, orders_written).
    """
    now = now or timezone.now()
    location_id = location.location_id
    order_dicts = dedupe_orders(order_dicts)

    previous_rows = list(
        EveMarketItemOrder.objects.filter(location_id=location_id)
    )
    sync = EveMarketOrderBookSync.objects.filter(
        location_id=location_id
    ).first()
    previous_synced_at = sync.last_synced_at if sync else None

    previous = orders_from_db_rows(previous_rows)
    current: list = []
    for raw in order_dicts:
        parsed = parse_esi_order(raw)
        if parsed is not None:
            current.append(parsed)

    type_ids = {o.type_id for o in previous} | {o.type_id for o in current}
    if baseline_by_type is None and type_ids:
        baseline_by_type = get_prices_by_type_id(list(type_ids))
    elif baseline_by_type is None:
        baseline_by_type = {}

    drafts = infer_sales_from_snapshots(
        previous,
        current,
        previous_synced_at,
        now,
        baseline_by_type=baseline_by_type,
    )

    types_cache = ensure_eve_types(type_ids, raise_on_error=True)

    sale_objs = [
        EveMarketInferredSale(
            location=location,
            item_id=draft.type_id,
            quantity=draft.quantity,
            price=draft.price,
            inferred_at=now,
            order_id=draft.order_id,
            reason=draft.reason,
        )
        for draft in drafts
        if draft.type_id in types_cache
    ]

    order_objs = []
    for raw in order_dicts:
        parsed = parse_esi_order(raw)
        if parsed is None or parsed.type_id not in types_cache:
            continue
        order_objs.append(
            EveMarketItemOrder(
                order_id=parsed.order_id,
                item_id=parsed.type_id,
                location=location,
                price=parsed.price,
                quantity=parsed.volume_remain,
                is_buy_order=parsed.is_buy_order,
                issuer_external_id=raw.get("issuer"),
                issued=parsed.issued,
                duration_days=parsed.duration_days,
            )
        )

    with transaction.atomic():
        if sale_objs:
            EveMarketInferredSale.objects.bulk_create(sale_objs)
        EveMarketItemOrder.objects.filter(location_id=location_id).delete()
        if order_objs:
            EveMarketItemOrder.objects.bulk_create(order_objs)
        EveMarketOrderBookSync.objects.update_or_create(
            location_id=location_id,
            defaults={"last_synced_at": now},
        )

    logger.info(
        "Order book snapshot applied: location_id=%s sales=%s orders=%s",
        location_id,
        len(sale_objs),
        len(order_objs),
    )
    return len(sale_objs), len(order_objs)


def sync_order_book_for_location(
    character_id: int | None, location_id: int
) -> tuple[int, int] | None:
    """
    Lock, fetch and apply an order-book snapshot for one location: a
    structure through ``character_id``, a station from the public orders.

    Inferred sales are kept forever: the monthly market report reads them.

    Returns (sales_created, orders_written), or None if lock/fetch skipped.
    """
    with single_flight(
        _lock_key(location_id), ORDER_BOOK_SYNC_LOCK_TTL
    ) as acquired:
        if not acquired:
            logger.info(
                "Order book sync already in progress for location_id=%s, skipping",
                location_id,
            )
            return None

        location = EveLocation.objects.filter(location_id=location_id).first()
        if not location:
            logger.warning(
                "Location %s not found, skipping order book sync", location_id
            )
            return None

        if not location.is_structure:
            order_dicts = fetch_station_orders(location)
        elif character_id:
            order_dicts = fetch_structure_orders_for_location(
                character_id, location_id
            )
        else:
            return None
        if order_dicts is None:
            return None

        sales, orders = apply_order_book_snapshot(location, order_dicts)
        return sales, orders

"""Weekly demand intensity + stockpile metrics on accepted items."""

from __future__ import annotations

import logging
import statistics
from dataclasses import dataclass, field
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from buyback.helpers.accepted_items import (
    DEFAULT_PI_LOOKBACK_DAYS,
    seed_accepted_items,
)
from buyback.helpers.demand import mineral_name_to_id_for_ores
from buyback.helpers.hangar import fetch_stockpile_quantities
from buyback.models import BuybackAcceptedItem
from industry.helpers.compressed_ore import ore_materials_per_portion
from industry.helpers.type_breakdown import (
    resolve_type_to_demand_import_leaves,
)
from industry.models import IndustryOrder

logger = logging.getLogger(__name__)

SHIP_CATEGORY_ID = 6


@dataclass
class RecentOrderDemand:
    """What recent industry orders import, and the products it is for.

    Both come from one pass over the orders, so an item with a quantity always
    has the products behind it.
    """

    # type_id → aggregated import-leaf quantity
    quantities: dict[int, int] = field(default_factory=dict)
    # import-leaf type_id → the ordered products that need it
    products_by_leaf: dict[int, set[int]] = field(default_factory=dict)
    # ordered product type_id → {type_id, name, quantity, is_ship}
    products: dict[int, dict] = field(default_factory=dict)

    def quantity_of(self, leaf_ids: set[int]) -> int:
        return sum(self.quantities.get(leaf_id, 0) for leaf_id in leaf_ids)

    def products_for(self, leaf_ids: set[int]) -> list[dict]:
        """Products that need any of these leaves, most ordered first."""
        product_ids: set[int] = set()
        for leaf_id in leaf_ids:
            product_ids |= self.products_by_leaf.get(leaf_id, set())
        return sorted(
            (self.products[product_id] for product_id in product_ids),
            key=lambda product: (-product["quantity"], product["name"]),
        )


def demand_from_recent_orders(
    *, lookback_days: int = DEFAULT_PI_LOOKBACK_DAYS
) -> RecentOrderDemand:
    """Import leaves of the last 90 days' industry orders, with their products."""
    since = timezone.now() - timedelta(days=lookback_days)
    demand = RecentOrderDemand()
    failed_type_ids: set[int] = set()
    orders = IndustryOrder.objects.filter(
        created_at__gte=since
    ).prefetch_related("items__eve_type__eve_group")
    for order in orders:
        for item in order.items.all():
            try:
                leaves = resolve_type_to_demand_import_leaves(
                    item.eve_type, item.quantity
                )
            except Exception:  # pylint: disable=broad-exception-caught
                # Skip the item, but say so: a skipped item lowers demand.
                if item.eve_type_id not in failed_type_ids:
                    logger.warning(
                        "Buyback demand: could not resolve import leaves "
                        "for type %s (order %s)",
                        item.eve_type_id,
                        order.pk,
                        exc_info=True,
                    )
                failed_type_ids.add(item.eve_type_id)
                continue
            product = demand.products.setdefault(
                item.eve_type_id,
                {
                    "type_id": item.eve_type_id,
                    "name": item.eve_type.name,
                    "quantity": 0,
                    "is_ship": item.eve_type.eve_group.eve_category_id
                    == SHIP_CATEGORY_ID,
                },
            )
            product["quantity"] += int(item.quantity)
            for leaf_id, qty in leaves.items():
                if int(qty) <= 0:
                    continue
                demand.quantities[int(leaf_id)] = demand.quantities.get(
                    int(leaf_id), 0
                ) + int(qty)
                demand.products_by_leaf.setdefault(int(leaf_id), set()).add(
                    item.eve_type_id
                )
    return demand


def demand_leaves_for_accepted_item(
    *,
    type_id: int,
    category: str,
    type_name: str,
    mineral_name_to_id: dict[str, int],
) -> set[int]:
    """The import leaves that make one allowlist row wanted (ore: its minerals)."""
    if category != BuybackAcceptedItem.Category.ORE:
        return {type_id}

    try:
        materials = ore_materials_per_portion(type_name)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Buyback demand: no ore materials for %s; demand counted as 0",
            type_name,
            exc_info=True,
        )
        return set()
    return {
        mineral_name_to_id[name]
        for name in materials or {}
        if name in mineral_name_to_id
    }


def assign_demand_statuses(
    quantities_by_item_id: dict[int, int],
) -> dict[int, str]:
    """
    Map BuybackAcceptedItem.pk → demand_status.

    surplus if qty==0; among positive qtys, <= median → low, else high.
    """
    positive = sorted(qty for qty in quantities_by_item_id.values() if qty > 0)
    median = statistics.median(positive) if positive else 0
    result: dict[int, str] = {}
    for item_id, qty in quantities_by_item_id.items():
        if qty <= 0:
            result[item_id] = BuybackAcceptedItem.DemandStatus.SURPLUS
        elif qty <= median:
            result[item_id] = BuybackAcceptedItem.DemandStatus.LOW
        else:
            result[item_id] = BuybackAcceptedItem.DemandStatus.HIGH
    return result


@transaction.atomic
def refresh_accepted_item_metrics(
    *,
    lookback_days: int = DEFAULT_PI_LOOKBACK_DAYS,
    stockpile_quantities: dict[int, int] | None = None,
    seed: bool = True,
    fetch_stockpile: bool = True,
) -> dict[str, int]:
    """Seed allowlist (optional), then write demand + stockpile onto accepted items."""
    seed_result = {"created": 0, "updated": 0, "seeded": 0}
    if seed:
        seed_result = seed_accepted_items()

    demand = demand_from_recent_orders(lookback_days=lookback_days)
    # fetch_stockpile=False: the caller already tried and the read failed.
    hangar_qty = stockpile_quantities
    if hangar_qty is None and fetch_stockpile:
        hangar_qty = fetch_stockpile_quantities()

    active_items = list(
        BuybackAcceptedItem.objects.filter(active=True).select_related(
            "eve_type"
        )
    )
    ore_names = [
        item.eve_type.name
        for item in active_items
        if item.category == BuybackAcceptedItem.Category.ORE
    ]
    mineral_name_to_id = mineral_name_to_id_for_ores(ore_names)

    qty_by_pk: dict[int, int] = {}
    for item in active_items:
        leaf_ids = demand_leaves_for_accepted_item(
            type_id=item.eve_type_id,
            category=item.category,
            type_name=item.eve_type.name,
            mineral_name_to_id=mineral_name_to_id,
        )
        qty_by_pk[item.pk] = demand.quantity_of(leaf_ids)
        item.demand_products = demand.products_for(leaf_ids)
    status_by_pk = assign_demand_statuses(qty_by_pk)
    now = timezone.now()
    updated = 0
    for item in active_items:
        item.demand_quantity = qty_by_pk.get(item.pk, 0)
        item.demand_status = status_by_pk.get(
            item.pk, BuybackAcceptedItem.DemandStatus.SURPLUS
        )
        update_fields = [
            "demand_quantity",
            "demand_products",
            "demand_status",
            "metrics_updated_at",
        ]
        # Unreadable assets keep the last known stockpile instead of zero.
        if hangar_qty is not None:
            item.stockpile_quantity = int(hangar_qty.get(item.eve_type_id, 0))
            update_fields.append("stockpile_quantity")
        item.metrics_updated_at = now
        item.save(update_fields=update_fields)
        updated += 1

    return {
        "seeded": seed_result.get("seeded", 0),
        "seed_created": seed_result.get("created", 0),
        "seed_updated": seed_result.get("updated", 0),
        "metrics_updated": updated,
    }

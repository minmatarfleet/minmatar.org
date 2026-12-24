"""What an order's ships need: minerals, PI and loyalty points.

Materials come from the same build plan as the planner, so an order and the
planner agree. "In buyback" counts ore as the minerals it refines into.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from eveuniverse.models import EveType

from app.cache import CachedRollup
from industry.helpers.blueprint_efficiency import (
    default_blueprint_me_te_percent,
    is_faction_navy_hull,
)
from industry.helpers.build_planner import plan_build
from industry.helpers.compressed_ore import reprocess_output
from industry.helpers.loyalty_store import (
    MILITIA_DEFAULT_NAMES,
    get_offer_for_blueprint_type,
)
from industry.helpers.plan_costing import bom_and_bpc_overrides
from industry.helpers.stored_data import stored_data
from industry.helpers.type_breakdown import get_blueprint_or_reaction_type_id
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryOrder,
    IndustryOrderLpOffer,
)

logger = logging.getLogger(__name__)

GROUP_MINERAL = 18
PLANETARY_CATEGORIES = frozenset({42, 43})  # P0, P1 to P4

MATERIALS = CachedRollup(
    key="industry:ship_materials:v1:{type_id}:{quantity}",
    ttl=60 * 60 * 24,
    lock_key="industry:ship_materials:computing:{type_id}:{quantity}",
    lock_ttl=60,
)


@dataclass(frozen=True)
class MaterialNeed:
    eve_type_id: int
    eve_type_name: str
    needed: int
    in_buyback: int


@dataclass
class OrderSupply:
    minerals: List[MaterialNeed] = field(default_factory=list)
    pi: List[MaterialNeed] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)


@dataclass
class LpNeed:
    corporation_id: int
    corporation_name: str
    needed: int = 0
    # (type id, name, quantity) of each navy ship the LP is for.
    ships: List[Tuple[int, str, int]] = field(default_factory=list)
    offers: List[IndustryOrderLpOffer] = field(default_factory=list)

    @property
    def offered(self) -> int:
        return sum(offer.quantity for offer in self.offers)


def _plan_materials(type_id: int, quantity: int) -> Dict[int, int]:
    bom_type_id, _, _ = bom_and_bpc_overrides(type_id)
    eve_type = EveType.objects.select_related("eve_group").get(id=bom_type_id)
    me, te = default_blueprint_me_te_percent(eve_type)
    # Cost indices price the jobs; they don't change what goes in.
    plan = plan_build(
        eve_type,
        quantity=quantity,
        blueprint_me=me / 100.0,
        blueprint_te=te / 100.0,
        manufacturing_index=0.0,
        reaction_index=0.0,
    )
    return {
        int(material_id): int(needed)
        for material_id, (_, needed) in plan.leaf_materials.items()
    }


def ship_materials(type_id: int, quantity: int) -> Dict[int, int]:
    """Material type id to quantity for a run of one ship, kept for a day."""
    return MATERIALS.get_or_compute(
        lambda: _plan_materials(type_id, quantity),
        type_id=type_id,
        quantity=quantity,
    )


def _buyback_stock() -> Tuple[Dict[int, int], Dict[str, int]]:
    """Buyback stock by type id, and the minerals its ore refines into."""
    # pylint: disable=import-outside-toplevel
    from buyback.helpers.remaining import available_stock_quantities
    from buyback.models import BuybackAcceptedItem

    stock = available_stock_quantities()
    minerals: Dict[str, int] = {}
    ores = BuybackAcceptedItem.objects.filter(
        category=BuybackAcceptedItem.Category.ORE, eve_type_id__in=stock
    ).values_list("eve_type_id", "eve_type__name")
    for type_id, name in ores:
        for mineral, quantity in reprocess_output(
            name, stock[type_id]
        ).items():
            minerals[mineral] = minerals.get(mineral, 0) + quantity
    return stock, minerals


def order_supply(order: IndustryOrder) -> OrderSupply:
    """Minerals and PI for every ship on the order, and what buyback has."""
    # Anyone can open the page: it must not call ESI or the SDE host.
    with stored_data():
        return _order_supply(order)


def _order_supply(order: IndustryOrder) -> OrderSupply:
    supply = OrderSupply()
    needed: Dict[int, int] = {}
    for item in order.items.all():
        try:
            materials = ship_materials(item.eve_type_id, item.quantity)
        except Exception:  # pylint: disable=broad-exception-caught
            # One ship without a recipe must not hide the others' materials.
            logger.warning(
                "Order supply: no build plan for type %s",
                item.eve_type_id,
                exc_info=True,
            )
            materials = {}
        if not materials or set(materials) == {item.eve_type_id}:
            supply.missing.append(item.eve_type.name)
            continue
        for type_id, quantity in materials.items():
            needed[type_id] = needed.get(type_id, 0) + quantity
    if not needed:
        return supply

    stock, refined = _buyback_stock()
    types = EveType.objects.filter(id__in=needed).select_related("eve_group")
    for eve_type in types:
        is_mineral = eve_type.eve_group_id == GROUP_MINERAL
        if not is_mineral and (
            eve_type.eve_group.eve_category_id not in PLANETARY_CATEGORIES
        ):
            continue
        in_buyback = stock.get(eve_type.id, 0)
        if is_mineral:
            in_buyback += refined.get(eve_type.name, 0)
        (supply.minerals if is_mineral else supply.pi).append(
            MaterialNeed(
                eve_type_id=eve_type.id,
                eve_type_name=eve_type.name,
                needed=needed[eve_type.id],
                in_buyback=in_buyback,
            )
        )
    # Minerals in the game's order (Tritanium to Megacyte), PI by name.
    supply.minerals.sort(key=lambda row: row.eve_type_id)
    supply.pi.sort(key=lambda row: row.eve_type_name)
    return supply


def _navy_offer(eve_type: EveType):
    """The LP store offer for a navy ship's blueprint, or None."""
    if not is_faction_navy_hull(eve_type):
        return None
    _, blueprint_type_id, _ = bom_and_bpc_overrides(eve_type.id)
    if blueprint_type_id is None:
        blueprint_type_id = get_blueprint_or_reaction_type_id(eve_type)
    if blueprint_type_id is None:
        return None
    return get_offer_for_blueprint_type(blueprint_type_id)


def order_lp_needs(order: IndustryOrder) -> List[LpNeed]:
    """The LP each navy ship's blueprints cost, by currency, with offers."""
    needs: Dict[int, LpNeed] = {}
    items = order.items.select_related("eve_type__eve_group__eve_category")
    for item in items:
        # Anyone can open the page: it must not start an ESI sync.
        with stored_data():
            offer = _navy_offer(item.eve_type)
        if offer is None or offer.lp_cost <= 0:
            continue
        corporation_id = int(offer.corporation_id)
        need = needs.setdefault(
            corporation_id,
            LpNeed(
                corporation_id, MILITIA_DEFAULT_NAMES.get(corporation_id, "")
            ),
        )
        packs = -(-item.quantity // max(int(offer.quantity), 1))
        need.needed += packs * int(offer.lp_cost)
        need.ships.append(
            (item.eve_type_id, item.eve_type.name, item.quantity)
        )
    names = IndustryLoyaltyPoint.objects.filter(
        corporation_id__in=needs
    ).values_list("corporation_id", "name")
    for corporation_id, name in names:
        needs[int(corporation_id)].corporation_name = name
    for lp_offer in order.lp_offers.select_related("character"):
        need = needs.get(int(lp_offer.corporation_id))
        if need is not None:
            need.offers.append(lp_offer)
    return sorted(needs.values(), key=lambda need: -need.needed)

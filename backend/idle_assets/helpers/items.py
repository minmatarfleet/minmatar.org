"""Fitting items pilots have and our open fitting orders still have to buy.

The site holds and moves nothing: the pilot contracts the items to whoever
made the order, for `PAYS` of what they cost in Jita.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from django.db.models import Sum
from eveuniverse.models import EveType

from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.characters.identity import (
    owned_by_q,
    primary_characters_for_users,
)
from idle_assets.helpers.places import Place, places
from industry.models import CharacterStock
from market.helpers.pricing import get_prices_by_type_id
from market.models import FittingBuyOrderItem
from market.models.fitting_buy_order import FittingBuyOrderStatus

# Below Jita, so the buyer saves the haul, and more than a pilot keeps after
# hauling it there and paying sales tax.
PAYS_PERCENT = 90


@dataclass(frozen=True)
class NeededItem:
    type_id: int
    type_name: str
    have: int
    need: int
    isk: int


@dataclass(frozen=True)
class ItemContract:
    """One item exchange: from one character, at one place, to one buyer."""

    character_id: int
    character_name: str
    buyer_id: int
    buyer_name: str
    place: Place
    lines: tuple[tuple[int, str, int], ...]
    isk: int


def _buyers(user) -> dict[int, list[tuple[object, int]]]:
    """Type -> (buyer's main, units) of every open order but the pilot's own,
    the oldest order first."""
    rows = list(
        FittingBuyOrderItem.objects.filter(buy_qty__gt=0)
        .exclude(
            order__status__in=FittingBuyOrderStatus.hidden_from_default_list()
        )
        .exclude(order__owner=user)
        .order_by("order__created_at", "order_id")
        .values_list("eve_type_id", "order__owner_id", "buy_qty")
    )
    mains = primary_characters_for_users({row[1] for row in rows})
    out: dict[int, list[tuple[object, int]]] = defaultdict(list)
    for type_id, owner_id, quantity in rows:
        main = mains.get(owner_id)
        if main and main.alliance_id in FL33T_MEMBER_ALLIANCE_IDS:
            out[type_id].append((main, quantity))
    return out


def needed_items(user) -> tuple[list[NeededItem], list[ItemContract]]:
    """What the pilot has that our orders need, dearest first, and the
    contracts that sell it."""
    buyers = _buyers(user)
    stock = list(
        CharacterStock.objects.filter(
            owned_by_q(user.id, "character__"),
            character__esi_deleted=False,
            type_id__in=list(buyers),
        )
        .values_list(
            "type_id",
            "location_id",
            "character__character_id",
            "character__character_name",
        )
        .annotate(units=Sum("quantity"))
        # The biggest pile first, so a sale is as few contracts as it can be.
        .order_by("-units", "location_id")
    )
    if not stock:
        return [], []
    type_ids = {row[0] for row in stock}
    names = dict(
        EveType.objects.filter(id__in=type_ids).values_list("id", "name")
    )
    prices = {
        type_id: price * PAYS_PERCENT // 100
        for type_id, price in get_prices_by_type_id(sorted(type_ids)).items()
    }
    found = places({row[1] for row in stock})
    left = {
        type_id: [list(row) for row in rows]
        for type_id, rows in buyers.items()
    }
    have: dict[int, int] = defaultdict(int)
    sold: dict[int, int] = defaultdict(int)
    contracts: dict[tuple, dict[int, int]] = defaultdict(
        lambda: defaultdict(int)
    )
    for type_id, location_id, character_id, character_name, units in stock:
        have[type_id] += units
        # A contract names the station, and nobody sells for nothing.
        if not prices.get(type_id) or not found[location_id].full_name:
            continue
        for order in left[type_id]:
            main, wanted = order
            taken = min(units, wanted)
            if not taken:
                continue
            order[1] -= taken
            units -= taken
            sold[type_id] += taken
            contracts[character_id, character_name, main, location_id][
                type_id
            ] += taken
    items = [
        NeededItem(
            type_id=type_id,
            type_name=names.get(type_id, str(type_id)),
            have=have[type_id],
            need=sum(quantity for _, quantity in buyers[type_id]),
            isk=units * prices[type_id],
        )
        for type_id, units in sold.items()
    ]
    items.sort(key=lambda item: (-item.isk, item.type_name))
    sales = [
        ItemContract(
            character_id=character_id,
            character_name=character_name,
            buyer_id=main.character_id,
            buyer_name=main.character_name,
            place=found[location_id],
            lines=tuple(
                sorted(
                    (
                        (type_id, names.get(type_id, str(type_id)), units)
                        for type_id, units in lines.items()
                    ),
                    key=lambda line: line[1],
                )
            ),
            isk=sum(
                units * prices[type_id] for type_id, units in lines.items()
            ),
        )
        for (
            character_id,
            character_name,
            main,
            location_id,
        ), lines in contracts.items()
    ]
    sales.sort(key=lambda sale: -sale.isk)
    return items, sales

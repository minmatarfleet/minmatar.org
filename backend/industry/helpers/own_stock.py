"""What a pilot has to build with: from their characters' ESI assets at our
build locations (`store_character_stock`), or the list they pasted instead."""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, List, Tuple

from django.db.models import Q
from eveuniverse.models import (
    EveIndustryActivityMaterial,
    EveStation,
    EveType,
)

from eveonline.helpers.db_sync import replace_with_bulk_create
from eveonline.models import EveCharacter, EveLocation
from industry.helpers.build_options import StockLine
from industry.helpers.plan_stock import parse_stock_paste
from industry.helpers.reported_facilities import facility_systems
from industry.models import CharacterStock, PastedStock
from market.models import FittingBuyOrderItem
from market.models.fitting_buy_order import FittingBuyOrderStatus

# Kinds of materials that are worth storing without asking what uses them:
# minerals and moon materials, components and datacores, reactions, ore,
# relics, decryptors, planetary materials.
MATERIAL_CATEGORIES = (4, 17, 24, 25, 34, 35, 42, 43)
# Where an item lies loose: a hangar, or a container in one. Not fitted, in a
# ship's hold or in asset safety.
LOOSE_FLAGS = frozenset(
    {"Hangar", "Deliveries", "Unlocked", "Locked", "AutoFit"}
)
# A full hangar is a few hundred kinds of items.
MAX_PASTE_LINES = 1_000

Stock = Tuple[Tuple[str, Tuple[StockLine, ...]], ...]


# From ESI -------------------------------------------------------------------


def _system_by_location() -> Dict[int, int]:
    """Every station and structure we know in a system we build in."""
    systems = {system_id for system_id, _ in facility_systems().values()}
    return {
        **dict(
            EveStation.objects.filter(
                eve_solar_system_id__in=systems
            ).values_list("id", "eve_solar_system_id")
        ),
        **dict(
            EveLocation.objects.filter(
                solar_system_id__in=systems
            ).values_list("location_id", "solar_system_id")
        ),
    }


def _loose_items(
    assets: Iterable[dict], locations: Iterable[int]
) -> Dict[Tuple[int, int], int]:
    """Units per (location, type) of what lies loose at the locations."""
    by_id = {asset["item_id"]: asset for asset in assets}
    locations = set(locations)
    totals: Dict[Tuple[int, int], int] = defaultdict(int)
    for asset in by_id.values():
        # An assembled ship or a container isn't a material.
        if asset["is_singleton"]:
            continue
        place, seen = asset, set()
        while (
            place["location_flag"] in LOOSE_FLAGS
            and place["location_id"] in by_id
            and place["item_id"] not in seen
        ):
            seen.add(place["item_id"])
            place = by_id[place["location_id"]]
        root = place["location_id"]
        if place["location_flag"] in LOOSE_FLAGS and root in locations:
            totals[root, asset["type_id"]] += asset["quantity"]
    return totals


def _materials(type_ids: Iterable[int]) -> set[int]:
    """The types among these that something is built from."""
    ids = set(type_ids)
    return set(
        EveType.objects.filter(
            Q(eve_group__eve_category_id__in=MATERIAL_CATEGORIES)
            | Q(
                id__in=EveIndustryActivityMaterial.objects.filter(
                    material_eve_type_id__in=ids
                ).values("material_eve_type_id")
            ),
            id__in=ids,
        ).values_list("id", flat=True)
    )


def _fitting_order_types(type_ids: Iterable[int]) -> set[int]:
    """The types among these that an open fitting order still has to buy:
    Idle assets asks pilots for them (docs/idle-assets.md)."""
    return set(
        FittingBuyOrderItem.objects.filter(
            buy_qty__gt=0, eve_type_id__in=set(type_ids)
        )
        .exclude(
            order__status__in=FittingBuyOrderStatus.hidden_from_default_list()
        )
        .values_list("eve_type_id", flat=True)
    )


def store_character_stock(character: EveCharacter, assets: List[dict]) -> int:
    """Keeps the materials and fitting order items among a character's ESI
    assets that lie where we build. Writes only when something changed. Returns the number of rows.
    """
    loose = _loose_items(assets, _system_by_location())
    types = {type_id for _, type_id in loose}
    wanted = _materials(types) | _fitting_order_types(types)
    new = {key: units for key, units in loose.items() if key[1] in wanted}
    rows = CharacterStock.objects.filter(character=character)
    old = {
        (location_id, type_id): units
        for location_id, type_id, units in rows.values_list(
            "location_id", "type_id", "quantity"
        )
    }
    if new != old:
        replace_with_bulk_create(
            delete_queryset=rows,
            instances=[
                CharacterStock(
                    character=character,
                    location_id=location_id,
                    type_id=type_id,
                    quantity=units,
                )
                for (location_id, type_id), units in new.items()
            ],
        )
    return len(new)


# Pasted ---------------------------------------------------------------------


def pasted_stock(user) -> List[dict]:
    row = PastedStock.objects.filter(user=user).first()
    return row.lines if row else []


def paste_stock(user, paste: str) -> dict:
    """Keeps a pasted list as the pilot's stock. An empty one goes back to
    their assets. One where nothing is recognised changes nothing.
    Raises ValueError for a list we don't take."""
    if len(paste.splitlines()) > MAX_PASTE_LINES:
        raise ValueError(f"Paste at most {MAX_PASTE_LINES:,} lines")
    stock = parse_stock_paste(paste)
    lines = [
        {"type_id": type_id, "name": name, "quantity": stock.by_name[name]}
        for name, type_id in stock.name_to_type_id.items()
    ]
    if lines:
        PastedStock.objects.update_or_create(
            user=user, defaults={"lines": lines}
        )
    elif not paste.strip():
        PastedStock.objects.filter(user=user).delete()
    return {"lines": lines, "left_out": stock.unresolved_names}


# For the planner ------------------------------------------------------------


def own_stock(user) -> Stock:
    """What the pilot has at each planner location, by its key. A pasted list
    counts at all of them."""
    if not getattr(user, "is_authenticated", False):
        return ()
    systems = facility_systems()
    pasted = pasted_stock(user)
    if pasted:
        lines = tuple(
            sorted(
                (row["type_id"], row["name"], row["quantity"])
                for row in pasted
            )
        )
        return tuple((key, lines) for key in sorted(systems))
    rows = list(
        CharacterStock.objects.filter(
            character__user=user, character__esi_deleted=False
        ).values_list("location_id", "type_id", "quantity")
    )
    if not rows:
        return ()
    system_at = _system_by_location()
    names = dict(
        EveType.objects.filter(
            id__in={type_id for _, type_id, _ in rows}
        ).values_list("id", "name")
    )
    units: Dict[int, Dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for location_id, type_id, quantity in rows:
        if location_id in system_at and type_id in names:
            units[system_at[location_id]][type_id] += quantity
    return tuple(
        (
            key,
            tuple(
                (type_id, names[type_id], quantity)
                for type_id, quantity in sorted(units[system_id].items())
            ),
        )
        for key, (system_id, _) in sorted(systems.items())
        if system_id in units
    )

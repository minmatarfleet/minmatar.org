"""Keep blueprint recipes in step with CCP's JSONL static data export.

eveuniverse fetches blueprint activities lazily from a third-party SDE
mirror, which can lag CCP by months: new hulls such as the Tornado Fleet
Issue then have no blueprint, so the planner cannot build them. This fills
eveuniverse's industry tables straight from CCP's blueprints.jsonl, for the
hulls and the types the industry app uses that have none yet.

It never looks at a recipe twice either, so a blueprint CCP changed kept its
old materials (the carriers, December 2026). `refresh_changed_blueprints`
rewrites every stored recipe that differs from CCP's.
"""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Set

from django.db import transaction
from eveuniverse.models import (
    EveIndustryActivity,
    EveIndustryActivityDuration,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveIndustryActivitySkill,
    EveType,
)

from capabilities.engine.sde import _Source
from eveonline.helpers.universe import ensure_eve_types
from industry.helpers.type_breakdown import type_ids_in_breakdown
from industry.models import IndustryOrderItem, IndustryProduct

logger = logging.getLogger(__name__)

# CCP's activity keys in blueprints.jsonl -> eveuniverse activity ids.
ACTIVITY_IDS: Dict[str, int] = {
    "manufacturing": 1,
    "research_time": 3,
    "research_material": 4,
    "copying": 5,
    "invention": 8,
    "reaction": 11,
}
BUILD_ACTIVITIES = ("manufacturing", "reaction")
CATEGORY_SHIP = 6


def wanted_product_type_ids() -> Set[int]:
    """Every published hull, plus the types the industry app builds or orders."""
    ids = (
        set(IndustryProduct.objects.values_list("eve_type_id", flat=True))
        | set(IndustryOrderItem.objects.values_list("eve_type_id", flat=True))
        | set(
            EveType.objects.filter(
                eve_group__eve_category_id=CATEGORY_SHIP, published=True
            ).values_list("id", flat=True)
        )
    )
    return {int(i) for i in ids if i}


def _built_products(row: dict) -> List[int]:
    activities = row.get("activities") or {}
    return [
        int(p["typeID"])
        for key in BUILD_ACTIVITIES
        for p in (activities.get(key) or {}).get("products") or []
    ]


def reaction_products(rows: Iterable[dict]) -> Set[int]:
    """Every reaction formula's product: the reactions tracker prices them all."""
    return {
        int(p["typeID"])
        for row in rows
        for p in ((row.get("activities") or {}).get("reaction") or {}).get(
            "products"
        )
        or []
    }


def missing_blueprints(
    rows: Iterable[dict], wanted: Set[int]
) -> Dict[int, dict]:
    """{blueprint id: row} for wanted products and reaction formulas that
    have no stored recipe."""
    rows = list(rows)
    wanted = set(wanted) | reaction_products(rows)
    have = set(
        EveIndustryActivityProduct.objects.filter(
            product_eve_type_id__in=wanted,
            activity_id__in=[ACTIVITY_IDS[k] for k in BUILD_ACTIVITIES],
        ).values_list("product_eve_type_id", flat=True)
    )
    need = wanted - have
    if not need:
        return {}
    return {
        int(row["_key"]): row
        for row in rows
        if need.intersection(_built_products(row))
    }


# (model, CCP list key, eveuniverse type field, CCP value key, model field)
_TYPE_ROWS = (
    (
        EveIndustryActivityMaterial,
        "materials",
        "material_eve_type_id",
        "quantity",
        "quantity",
    ),
    (
        EveIndustryActivityProduct,
        "products",
        "product_eve_type_id",
        "quantity",
        "quantity",
    ),
    (
        EveIndustryActivitySkill,
        "skills",
        "skill_eve_type_id",
        "level",
        "level",
    ),
)

# What decides a build's cost: materials and products.
_RECIPE_ROWS = _TYPE_ROWS[:2]


def _referenced_type_ids(blueprints: Dict[int, dict]) -> Set[int]:
    type_ids: Set[int] = set(blueprints)
    for row in blueprints.values():
        for activity in (row.get("activities") or {}).values():
            for _, key, _, _, _ in _TYPE_ROWS:
                type_ids.update(
                    int(x["typeID"]) for x in activity.get(key) or []
                )
    return type_ids


def _activity_rows(
    blueprint_id: int, activity_id: int, activity: dict, known: Set[int]
) -> List[tuple]:
    """(model, instance) rows for one blueprint activity."""
    common = {"eve_type_id": blueprint_id, "activity_id": activity_id}
    rows: List[tuple] = []
    if activity.get("time") is not None:
        rows.append(
            (
                EveIndustryActivityDuration,
                EveIndustryActivityDuration(
                    time=int(activity["time"]), **common
                ),
            )
        )
    for model, key, type_field, value_key, field in _TYPE_ROWS:
        for item in activity.get(key) or []:
            type_id = int(item["typeID"])
            if type_id not in known:
                continue
            value = int(item.get(value_key) or 1)
            rows.append(
                (model, model(**{type_field: type_id, field: value}, **common))
            )
    return rows


def store_blueprints(blueprints: Dict[int, dict]) -> int:
    """Write every activity of these blueprints. Returns how many were stored."""
    if not blueprints:
        return 0
    known = set(ensure_eve_types(_referenced_type_ids(blueprints)))
    for name, activity_id in ACTIVITY_IDS.items():
        EveIndustryActivity.objects.get_or_create(
            id=activity_id,
            defaults={"name": name, "description": name.replace("_", " ")},
        )
    by_model: Dict[type, list] = {}
    stored = 0
    for blueprint_id, row in blueprints.items():
        if blueprint_id not in known:
            logger.warning("Blueprint type %s is not in EveType", blueprint_id)
            continue
        stored += 1
        for name, activity in (row.get("activities") or {}).items():
            if name not in ACTIVITY_IDS:
                continue
            for model, obj in _activity_rows(
                blueprint_id, ACTIVITY_IDS[name], activity, known
            ):
                by_model.setdefault(model, []).append(obj)
    with transaction.atomic():
        for model, objs in by_model.items():
            model.objects.bulk_create(objs, ignore_conflicts=True)
    return stored


# {(model, blueprint id): rows as (activity, type id, value)}
_Recipes = Dict[tuple, Counter]


def _stored_recipes() -> _Recipes:
    """Every stored manufacturing and reaction row, materials and products."""
    recipes: _Recipes = {}
    for model, _, type_field, _, field in _RECIPE_ROWS:
        for blueprint_id, *row in model.objects.filter(
            activity_id__in=[ACTIVITY_IDS[k] for k in BUILD_ACTIVITIES]
        ).values_list("eve_type_id", "activity_id", type_field, field):
            recipes.setdefault((model, blueprint_id), Counter())[
                tuple(row)
            ] += 1
    return recipes


def _ccp_recipe(row: dict, key: str, value_key: str) -> Counter:
    activities = row.get("activities") or {}
    return Counter(
        (ACTIVITY_IDS[name], int(x["typeID"]), int(x.get(value_key) or 1))
        for name in BUILD_ACTIVITIES
        for x in (activities.get(name) or {}).get(key) or []
    )


def changed_blueprints(rows: Iterable[dict]) -> Dict[int, dict]:
    """{blueprint id: row} for stored recipes whose materials or products
    differ from CCP's. One CCP gives no product any more is left alone."""
    stored = _stored_recipes()
    have = {blueprint_id for _, blueprint_id in stored}
    return {
        int(row["_key"]): row
        for row in rows
        if int(row["_key"]) in have
        and _built_products(row)
        and any(
            stored.get((model, int(row["_key"])), Counter())
            != _ccp_recipe(row, key, value_key)
            for model, key, _, value_key, _ in _RECIPE_ROWS
        )
    }


def _clear_breakdowns(product_ids: Set[int]) -> None:
    """Drop the stored component trees these products are in; each is worked
    out again when next read. update(), because save() rebuilds supplied_for.
    """
    stale = [
        pk
        for pk, breakdown in IndustryProduct.objects.filter(
            breakdown__isnull=False
        ).values_list("pk", "breakdown")
        if product_ids & type_ids_in_breakdown(breakdown)
    ]
    IndustryProduct.objects.filter(pk__in=stale).update(breakdown=None)


def refresh_changed_blueprints(path: str | Path) -> int:
    """Rewrite stored recipes that differ from a CCP zip or directory."""
    changed = changed_blueprints(_Source(path).rows("blueprints"))
    if not changed:
        return 0
    # A material ESI can't give us would be left out: keep the old recipe
    # whole rather than store one that is too cheap.
    known = set(ensure_eve_types(_referenced_type_ids(changed)))
    complete = {
        blueprint_id: row
        for blueprint_id, row in changed.items()
        if _referenced_type_ids({blueprint_id: row}) <= known
    }
    if len(complete) < len(changed):
        logger.warning(
            "Kept the old recipe of blueprints with unknown types: %s",
            sorted(set(changed) - set(complete)),
        )
    with transaction.atomic():
        for model in (
            EveIndustryActivityDuration,
            *(entry[0] for entry in _TYPE_ROWS),
        ):
            model.objects.filter(
                eve_type_id__in=complete,
                activity_id__in=ACTIVITY_IDS.values(),
            ).delete()
        stored = store_blueprints(complete)
        _clear_breakdowns(
            {p for row in complete.values() for p in _built_products(row)}
        )
    if stored:
        logger.info(
            "Updated %s changed blueprint(s) from CCP's SDE: %s",
            stored,
            sorted(complete),
        )
    return stored


def load_missing_blueprints(path: str | Path) -> int:
    """Fill missing recipes for wanted types from a CCP zip or directory."""
    wanted = wanted_product_type_ids()
    if not wanted:
        return 0
    blueprints = missing_blueprints(_Source(path).rows("blueprints"), wanted)
    stored = store_blueprints(blueprints)
    if stored:
        logger.info("Loaded %s blueprint(s) from CCP's SDE", stored)
    return stored

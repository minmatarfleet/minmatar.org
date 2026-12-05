from __future__ import annotations

import logging
import re
from collections import defaultdict

from eveuniverse.models import EveType
from fittings.eft import item_quantities
from fittings.models import EveFitting

from market.helpers.contract_stock import MATCH_THRESHOLD

logger = logging.getLogger(__name__)

# Hull, modules, subsystems, and rigs — exclude charges/drones/paste/fuel.
_STRUCTURAL_CATEGORIES = frozenset({"Ship", "Module", "Subsystem"})

_TAG_PREFIX = re.compile(r"^\[[^\]]+\]\s*")


def strip_fitting_tag(name: str) -> str:
    """Lowercase fitting/contract title with a leading [TAG] removed."""
    return _TAG_PREFIX.sub("", (name or "").strip()).strip().lower()


def valid_contract_item_rows(
    raw_items: list[dict | None], contract_id: int | None = None
) -> list[dict]:
    """ESI item rows that have a ``type_id``; ESI sometimes sends ``None`` rows."""
    rows = [row for row in raw_items if row and row.get("type_id")]
    if len(rows) != len(raw_items):
        logger.warning(
            "Skipped %d ESI contract item rows without a type_id (contract %s)",
            len(raw_items) - len(rows),
            contract_id,
        )
    return rows


def normalize_contract_items(
    raw_items: list[dict | None], contract_id: int | None = None
) -> dict[int, int]:
    """Aggregate per-slot ESI rows into {type_id: quantity} for included items."""
    aggregated = defaultdict(int)
    for row in valid_contract_item_rows(raw_items, contract_id):
        if not row.get("is_included", True):
            continue
        type_id = row["type_id"]
        quantity = row.get("quantity", 1) or 1
        aggregated[type_id] += quantity
    return dict(aggregated)


def fitting_type_quantities(fitting: EveFitting) -> dict[int, int]:
    """Full EFT type quantities including consumables (for missing/extra display)."""
    return fitting_type_quantities_bulk([fitting]).get(fitting.id, {})


def fitting_type_quantities_bulk(
    fittings: list[EveFitting],
) -> dict[int, dict[int, int]]:
    """
    Full EFT type quantities for many fittings in one EveType lookup.

    Returns ``{fitting_id: {type_id: qty}}``.
    """
    return eft_type_quantities_bulk({f.id: f.eft_format for f in fittings})


def eft_type_quantities_bulk(efts: dict) -> dict:
    """
    Full EFT type quantities for many EFT blocks in one EveType lookup.

    Takes ``{key: eft}`` and returns ``{key: {type_id: qty}}``. Names that
    match no EveType are left out.
    """
    if not efts:
        return {}
    per_key_names: dict = {}
    all_names: set[str] = set()
    for key, eft in efts.items():
        names = item_quantities(eft)
        per_key_names[key] = names
        all_names.update(names.keys())
    name_to_id = dict(
        EveType.objects.filter(name__in=all_names).values_list("name", "id")
    )
    result: dict = {}
    for key, names in per_key_names.items():
        aggregated: dict[int, int] = defaultdict(int)
        for name, qty in names.items():
            type_id = name_to_id.get(name)
            if type_id:
                aggregated[type_id] += qty
        result[key] = dict(aggregated)
    return result


def fitting_structural_type_quantities(fitting: EveFitting) -> dict[int, int]:
    """
    Hull/module/subsystem quantities only.

    Bulk charges and other consumables dominate FAX fits and erase Active vs
    Buffer discrimination if left in the match score.
    """
    per_name = item_quantities(fitting.eft_format)
    if not per_name:
        return {}
    names = list(per_name.keys())
    type_rows = EveType.objects.filter(name__in=names).values_list(
        "name", "id", "eve_group__eve_category__name"
    )
    name_to_meta = {
        name: (type_id, category) for name, type_id, category in type_rows
    }
    aggregated = defaultdict(int)
    for name, qty in per_name.items():
        meta = name_to_meta.get(name)
        if not meta:
            continue
        type_id, category = meta
        if category not in _STRUCTURAL_CATEGORIES:
            continue
        aggregated[type_id] += qty
    return dict(aggregated)


def _type_names_for_ids(type_ids: set[int]) -> dict[int, str]:
    if not type_ids:
        return {}
    return {
        row["id"]: row["name"]
        for row in EveType.objects.filter(id__in=type_ids).values("id", "name")
    }


def score_contract_against_fitting(
    contract_items: dict[int, int], fitting: EveFitting
) -> tuple[float, list[tuple[str, int]], list[tuple[str, int]]]:
    """
    Module-weighted coverage of fitting requirements.

    Score uses structural items only. Missing/extra lists still include the
    full EFT (consumables) for admin display.
    """
    score_items = fitting_structural_type_quantities(fitting)
    display_items = fitting_type_quantities(fitting)
    if not score_items and not display_items:
        return 0.0, [], []

    total_required = sum(score_items.values())
    matched = 0
    missing = []
    fit_type_ids = set(display_items.keys())
    type_names = _type_names_for_ids(fit_type_ids | set(contract_items.keys()))

    for type_id, required in score_items.items():
        have = contract_items.get(type_id, 0)
        matched += min(have, required)

    for type_id, required in display_items.items():
        have = contract_items.get(type_id, 0)
        if have < required:
            name = type_names.get(type_id, str(type_id))
            missing.append((name, required - have))

    extra = []
    for type_id, have in contract_items.items():
        required = display_items.get(type_id, 0)
        if have > required:
            name = type_names.get(type_id, str(type_id))
            extra.append((name, have - required))
        elif type_id not in fit_type_ids:
            name = type_names.get(type_id, str(type_id))
            extra.append((name, have))

    score = matched / total_required if total_required else 0.0
    return score, missing, extra


def fittings_for_contract_items(
    contract_items: dict[int, int],
    preferred_fitting: EveFitting | None = None,
) -> list[EveFitting]:
    """Active fittings whose hull is in the contract, plus a title hint if any."""
    hull_ids = [type_id for type_id in contract_items.keys() if type_id]
    fittings_by_id: dict[int, EveFitting] = {}
    if hull_ids:
        for fitting in EveFitting.objects.filter(
            deleted__isnull=True, ship_id__in=hull_ids
        ):
            fittings_by_id[fitting.id] = fitting
    if preferred_fitting is not None:
        fittings_by_id[preferred_fitting.id] = preferred_fitting
    return list(fittings_by_id.values())


def match_contract_to_fitting(
    contract_items: dict[int, int],
    candidates,
    preferred_fitting: EveFitting | None = None,
) -> tuple[
    EveFitting | None, float, list[tuple[str, int]], list[tuple[str, int]]
]:
    """Pick the highest-scoring candidate; ties prefer preferred_fitting."""
    best_fitting = None
    best_score = -1.0
    best_missing: list[tuple[str, int]] = []
    best_extra: list[tuple[str, int]] = []
    preferred_pk = preferred_fitting.pk if preferred_fitting else None

    for fitting in candidates:
        score, missing, extra = score_contract_against_fitting(
            contract_items, fitting
        )
        if score > best_score:
            best_score = score
            best_fitting = fitting
            best_missing = missing
            best_extra = extra
            continue
        if score < best_score or best_fitting is None:
            continue
        if preferred_pk is not None and fitting.pk == preferred_pk:
            best_fitting = fitting
            best_missing = missing
            best_extra = extra
        elif preferred_pk is None and fitting.ship_id:
            if (
                fitting.ship_id in contract_items
                and best_fitting.ship_id not in contract_items
            ):
                best_fitting = fitting
                best_missing = missing
                best_extra = extra

    if best_score < 0:
        return None, 0.0, [], []
    return best_fitting, best_score, best_missing, best_extra


def is_match_accepted(score: float) -> bool:
    return score >= MATCH_THRESHOLD

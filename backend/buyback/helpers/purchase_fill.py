"""Match a purchase paste against remaining buyback contract stock."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

from eveonline.helpers.universe import resolve_types_by_name
from eveonline.models import EveCharacter
from eveuniverse.models import EveType

from buyback.helpers.classify import (
    BuybackCategory,
    classify_eve_type,
)
from buyback.helpers.ore_names import (
    buyback_ore_family,
    compressed_buyback_ore_base,
)
from buyback.helpers.paste import parse_eve_paste
from buyback.helpers.purchase_refine import (
    PurchaseRefine,
    build_purchase_refine,
)
from buyback.helpers.remaining import remaining_sale_quantities
from buyback.helpers.sell_pricing import (
    contract_total_isk,
    line_total,
    unit_prices_for_types,
)
from buyback.models import EveBuybackSettings
from industry.helpers.compressed_ore import (
    MINERAL_NAMES,
    PRIMARY_BELT_ORE_FOR_MINERAL,
    ore_reprocessing_yields,
)
from industry.helpers.producers import ORE_BATCH_SIZE
from industry.helpers.reported_facilities import costs_internally

logger = logging.getLogger(__name__)


def _ore_yields(name: str, refine_rate: float) -> dict[str, float]:
    """Per-unit yields, including II/III/IV-Grade and moon-variant content."""
    return ore_reprocessing_yields(name, refine_rate=refine_rate)


@dataclass
class FillPick:
    type_id: int
    name: str
    quantity: int
    fill_source: str
    unit_price: float | None
    line_total: float | None


@dataclass
class FillShortfall:
    name: str
    quantity: int
    type_id: int | None = None


@dataclass
class PurchaseFill:
    picks: list[FillPick] = field(default_factory=list)
    shortfalls: list[FillShortfall] = field(default_factory=list)
    unresolved_names: list[str] = field(default_factory=list)
    janice_tsv: str = ""
    shortfall_tsv: str = ""
    contract_total: int = 0
    refine_rate: float = 0.0
    refine_rate_source: str = ""
    facility_key: str = ""
    facility_name: str = ""
    sell_price_basis: str = ""
    sell_markup: float = 0.0


def _tsv(rows: list[tuple[str, int]]) -> str:
    return "\r\n".join(f"{name}\t{qty}" for name, qty in rows if qty > 0)


def _add_pick(picks: dict[int, FillPick], pick: FillPick) -> None:
    existing = picks.get(pick.type_id)
    if existing is None:
        picks[pick.type_id] = pick
        return
    existing.quantity += pick.quantity
    if pick.fill_source == "refine":
        existing.fill_source = "refine"


def _credit_minerals(
    remaining_minerals: dict[str, int],
    outputs: dict[str, float],
    quantity: int,
) -> None:
    for name, per_unit in outputs.items():
        if name not in remaining_minerals or per_unit <= 0:
            continue
        credited = int(math.floor(per_unit * quantity))
        if credited <= 0:
            continue
        remaining_minerals[name] = max(0, remaining_minerals[name] - credited)


def _family_on_hand(
    remaining: dict[int, int],
    ore_lots: list[tuple[int, EveType, dict[str, float]]],
    mineral: str,
    family: str,
) -> bool:
    for type_id, eve_type, yields in ore_lots:
        if remaining.get(type_id, 0) <= 0 or yields.get(mineral, 0) <= 0:
            continue
        if compressed_buyback_ore_base(eve_type.name) == family:
            return True
    return False


def _next_mineral(
    remaining_minerals: dict[str, int],
    remaining: dict[int, int],
    ore_lots: list[tuple[int, EveType, dict[str, float]]],
) -> str | None:
    """Pick the mineral to cover next.

    Tritanium is covered from Veldspar before any larger mineral. Otherwise
    a Pyerite-heavy paste burns Scordite and the Tritanium byproduct leaves
    the Veldspar stock unused.
    """
    positive = {
        name: qty for name, qty in remaining_minerals.items() if qty > 0
    }
    if not positive:
        return None
    veld = PRIMARY_BELT_ORE_FOR_MINERAL.get("Tritanium")
    if (
        positive.get("Tritanium", 0) > 0
        and veld
        and _family_on_hand(remaining, ore_lots, "Tritanium", veld)
    ):
        return "Tritanium"
    return max(positive, key=lambda name: positive[name])


def _allocate_ore_for_minerals(
    remaining: dict[int, int],
    lots: dict[int, EveType],
    remaining_minerals: dict[str, int],
    refine: PurchaseRefine,
    picks: dict[int, FillPick],
) -> None:
    ore_lots: list[tuple[int, EveType, dict[str, float]]] = []
    for type_id, eve_type in lots.items():
        if remaining.get(type_id, 0) <= 0:
            continue
        if classify_eve_type(eve_type).category != BuybackCategory.ORE:
            continue
        yields = _ore_yields(eve_type.name, refine.rate_for_ore(eve_type.name))
        mineral_yields = {
            name: qty
            for name, qty in yields.items()
            if name in MINERAL_NAMES and qty > 0
        }
        if mineral_yields:
            ore_lots.append((type_id, eve_type, mineral_yields))

    while True:
        mineral = _next_mineral(remaining_minerals, remaining, ore_lots)
        if mineral is None:
            return
        need = remaining_minerals[mineral]
        preferred = PRIMARY_BELT_ORE_FOR_MINERAL.get(mineral)
        ranked: list[tuple[tuple, int, EveType, dict[str, float]]] = []
        for type_id, eve_type, yields in ore_lots:
            on_hand = remaining.get(type_id, 0)
            per_unit = yields.get(mineral, 0.0)
            if on_hand <= 0 or per_unit <= 0:
                continue
            base = compressed_buyback_ore_base(eve_type.name)
            ranked.append(
                (
                    (
                        0 if base == preferred else 1,
                        -per_unit,
                        eve_type.name,
                    ),
                    type_id,
                    eve_type,
                    yields,
                )
            )
        if not ranked:
            return
        ranked.sort(key=lambda row: row[0])
        _, type_id, eve_type, yields = ranked[0]
        per_unit = yields[mineral]
        take = min(
            remaining[type_id],
            max(1, math.ceil(need / per_unit)),
        )
        remaining[type_id] -= take
        _add_pick(
            picks,
            FillPick(
                type_id=type_id,
                name=eve_type.name,
                quantity=take,
                fill_source="refine",
                unit_price=None,
                line_total=None,
            ),
        )
        _credit_minerals(remaining_minerals, yields, take)


def _allocate_same_family_ore(
    remaining: dict[int, int],
    lots: dict[int, EveType],
    leftover: int,
    family: str,
    picks: dict[int, FillPick],
) -> int:
    """Fill leftover requested ore from the same family only. Returns unfilled qty."""
    if leftover <= 0 or not family:
        return leftover
    ranked: list[tuple[tuple, int, EveType]] = []
    for type_id, eve_type in lots.items():
        if remaining.get(type_id, 0) <= 0:
            continue
        if buyback_ore_family(eve_type.name) != family:
            continue
        exact = eve_type.name == f"Compressed {family}"
        ranked.append(((0 if exact else 1, eve_type.name), type_id, eve_type))
    ranked.sort(key=lambda row: row[0])
    for _, type_id, eve_type in ranked:
        if leftover <= 0:
            break
        take = min(remaining[type_id], leftover)
        if take <= 0:
            continue
        remaining[type_id] -= take
        leftover -= take
        _add_pick(
            picks,
            FillPick(
                type_id=type_id,
                name=eve_type.name,
                quantity=take,
                fill_source="refine",
                unit_price=None,
                line_total=None,
            ),
        )
    return leftover


def _quantize_compressed_ore_picks(
    picks: dict[int, FillPick], remaining: dict[int, int]
) -> None:
    """Sell compressed ore in reprocessable lots of ORE_BATCH_SIZE."""
    for type_id, pick in list(picks.items()):
        if not compressed_buyback_ore_base(pick.name):
            continue
        quantized = (pick.quantity // ORE_BATCH_SIZE) * ORE_BATCH_SIZE
        extra = pick.quantity - quantized
        if extra:
            remaining[type_id] = remaining.get(type_id, 0) + extra
            pick.quantity = quantized
        if pick.quantity <= 0:
            del picks[type_id]


# Names no structure, so it refines in the best reported refinery, whoever
# may see it.
@costs_internally
def fill_purchase(  # noqa: C901
    paste: str,
    *,
    settings: EveBuybackSettings | None = None,
    exclude_order_id: int | None = None,
    character: EveCharacter | None = None,
    facility_key: str | None = None,
    use_reprocessing_implants: bool = False,
) -> PurchaseFill:
    """Turn an EVE paste into hangar picks vs leftover demand."""
    loaded = settings or EveBuybackSettings.load()
    refine = build_purchase_refine(
        settings=loaded,
        character=character,
        facility_key=facility_key,
        use_reprocessing_implants=use_reprocessing_implants,
    )
    result = PurchaseFill(
        refine_rate=refine.refine_rate,
        refine_rate_source=refine.refine_rate_source,
        facility_key=refine.facility_key,
        facility_name=refine.facility_name,
        sell_price_basis=loaded.sell_price_basis,
        sell_markup=float(loaded.sell_markup),
    )
    lines = parse_eve_paste(paste)
    if not lines:
        return result

    resolved = resolve_types_by_name(
        [line.name for line in lines], case_insensitive=True
    )
    remaining = remaining_sale_quantities(exclude_order_id=exclude_order_id)
    lot_ids = set(remaining)
    for eve_type in resolved.values():
        if eve_type is not None:
            lot_ids.add(eve_type.id)
    lots = {
        eve_type.id: eve_type
        for eve_type in EveType.objects.filter(id__in=lot_ids).select_related(
            "eve_group", "eve_group__eve_category"
        )
    }

    picks: dict[int, FillPick] = {}
    remaining_minerals: dict[str, int] = {}
    unmatched: list[tuple[str, int, EveType | None]] = []

    for line in lines:
        eve_type = resolved.get(line.name)
        if eve_type is None:
            result.unresolved_names.append(line.name)
            unmatched.append((line.name, line.quantity, None))
            continue
        lots.setdefault(eve_type.id, eve_type)
        on_hand = remaining.get(eve_type.id, 0)
        take = min(on_hand, line.quantity)
        leftover = line.quantity - take
        if take > 0:
            remaining[eve_type.id] = on_hand - take
            _add_pick(
                picks,
                FillPick(
                    type_id=eve_type.id,
                    name=eve_type.name,
                    quantity=take,
                    fill_source="exact",
                    unit_price=None,
                    line_total=None,
                ),
            )
        if leftover <= 0:
            continue
        if eve_type.name in MINERAL_NAMES:
            remaining_minerals[eve_type.name] = (
                remaining_minerals.get(eve_type.name, 0) + leftover
            )
            continue
        classified = classify_eve_type(eve_type)
        if classified.category == BuybackCategory.ORE:
            family = buyback_ore_family(eve_type.name)
            leftover = _allocate_same_family_ore(
                remaining, lots, leftover, family or "", picks
            )
            if leftover > 0:
                unmatched.append((eve_type.name, leftover, eve_type))
            continue
        unmatched.append((eve_type.name, leftover, eve_type))

    _allocate_ore_for_minerals(
        remaining, lots, remaining_minerals, refine, picks
    )
    _quantize_compressed_ore_picks(picks, remaining)

    for name, qty in remaining_minerals.items():
        if qty > 0:
            mineral_type = EveType.objects.filter(name=name).first()
            result.shortfalls.append(
                FillShortfall(
                    name=name,
                    quantity=qty,
                    type_id=mineral_type.id if mineral_type else None,
                )
            )
    for name, qty, eve_type in unmatched:
        if qty > 0:
            result.shortfalls.append(
                FillShortfall(
                    name=name,
                    quantity=qty,
                    type_id=eve_type.id if eve_type else None,
                )
            )

    priced = unit_prices_for_types(
        list(picks.keys()),
        settings=loaded,
    )
    ordered_picks: list[FillPick] = []
    priced_totals = []
    for pick in sorted(picks.values(), key=lambda row: row.name.lower()):
        unit = priced.get(pick.type_id)
        if unit is None:
            # No live book, history or CCP price: never ship it at 0 ISK.
            # It stays in the hangar and the buyer sources it elsewhere.
            logger.warning(
                "Buyback purchase: no sell price for %s (%s); moved to "
                "shortfall",
                pick.name,
                pick.type_id,
            )
            result.shortfalls.append(
                FillShortfall(
                    name=pick.name,
                    quantity=pick.quantity,
                    type_id=pick.type_id,
                )
            )
            continue
        pick.unit_price = float(unit)
        total = line_total(unit, pick.quantity)
        pick.line_total = float(total)
        priced_totals.append(total)
        ordered_picks.append(pick)
    result.picks = ordered_picks
    result.contract_total = contract_total_isk(priced_totals)
    result.janice_tsv = _tsv(
        [(pick.name, pick.quantity) for pick in ordered_picks]
    )
    result.shortfall_tsv = _tsv(
        [(row.name, row.quantity) for row in result.shortfalls]
    )
    result.unresolved_names = list(dict.fromkeys(result.unresolved_names))
    return result

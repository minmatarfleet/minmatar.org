"""
"Fitting included" on an order line (#3557).

The line stays its hull: it is priced, claimed and built as the hull. When
the box is ticked the line also carries an EFT block, and the builder
delivers every hull fitted with it. Nothing in the block is dropped: each
fitted module, each loaded charge (kept as cargo, one per module line, the
way ``fittings.eft`` counts it), drones and cargo. Named and LP items are
allowed; the fit's contents are not priced and not checked against the
produced-only list.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from eveuniverse.models import EveType

from fittings.eft import parse_eft_header, parse_eft_items
from market.helpers.fitting_buy_custom import normalize_eft, resolve_custom_fit

logger = logging.getLogger(__name__)

DRONE_CATEGORY_ID = 18
FIGHTER_CATEGORY_ID = 87

# Display order of the groups in a fitting.
FIT_GROUPS = ("module", "drone", "cargo")


@dataclass(frozen=True)
class FitContentRow:
    type_id: int
    name: str
    quantity: int  # per hull
    group: str  # one of FIT_GROUPS


@dataclass
class OrderFitting:
    """An EFT block for a line, checked or read back from the line."""

    eft: str = ""
    fit_name: str = ""
    contents: List[FitContentRow] = field(default_factory=list)
    # m3 of everything in the fitting, hull not counted, per hull.
    volume_m3: float = 0.0
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def _items(eft: str) -> List[tuple]:
    """``(kind, name, quantity)`` for every item in the block but the hull."""
    out = []
    for item in parse_eft_items(eft):
        out.append(
            ("stacked" if item.stacked else "module", item.name, item.quantity)
        )
        if item.charge:
            # A loaded charge is cargo: the builder hands it in.
            out.append(("cargo", item.charge, 1))
    return out


def _read(eft: str) -> OrderFitting:
    """Contents and m3 of a block whose names were already checked."""
    _, fit_name = parse_eft_header(eft)
    fitting = OrderFitting(eft=eft, fit_name=fit_name or "")
    items = _items(eft)
    names = {name for _, name, _ in items}
    rows = EveType.objects.filter(name__in=names).values_list(
        "name", "id", "eve_group__eve_category_id", "packaged_volume", "volume"
    )
    by_name: Dict[str, tuple] = {row[0]: row[1:] for row in rows}
    missing = names - set(by_name)
    if missing:
        # A type renamed since the order was made: keep the rest visible.
        logger.warning("Fitting names no longer match: %s", sorted(missing))
    totals: Counter = Counter()
    volume = 0.0
    for kind, name, quantity in items:
        if name not in by_name:
            continue
        type_id, category_id, packaged, unpackaged = by_name[name]
        group = kind
        if kind == "stacked":
            group = (
                "drone"
                if category_id in (DRONE_CATEGORY_ID, FIGHTER_CATEGORY_ID)
                else "cargo"
            )
        totals[(group, type_id, name)] += quantity
        volume += (packaged or unpackaged or 0) * quantity
    fitting.contents = sorted(
        (
            FitContentRow(type_id=tid, name=name, quantity=qty, group=group)
            for (group, tid, name), qty in totals.items()
        ),
        key=lambda row: (FIT_GROUPS.index(row.group), row.name),
    )
    fitting.volume_m3 = round(volume, 2)
    return fitting


def check_fitting(eft: str, hull_type_id: int) -> OrderFitting:
    """
    Check a pasted EFT block for a line whose item is ``hull_type_id``.
    Every name must match an EveType exactly, and the block's hull must be
    the line's item; ``error`` says what is wrong.
    """
    custom = resolve_custom_fit(eft)
    if not custom.ok:
        return OrderFitting(eft=custom.eft, error=custom.error)
    if custom.ship_id != int(hull_type_id):
        return OrderFitting(
            eft=custom.eft,
            error=(
                f"The fit is for a {custom.ship_name}; paste a fit for "
                "this line's hull."
            ),
        )
    return _read(custom.eft)


def line_fitting(item) -> Optional[OrderFitting]:
    """The fitting a line includes, or None when the box is not ticked."""
    if not item.fitting_included:
        return None
    return _read(normalize_eft(item.fit_eft))


def order_line_label(item) -> str:
    """A line's name in messages, saying when the fitting is included."""
    name = item.eve_type.name
    return f"{name} (fitting included)" if item.fitting_included else name

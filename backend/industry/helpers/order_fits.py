"""
"Fitting included" on an order line (#3557).

The line stays its hull: it is priced, claimed and built as the hull. When
the box is ticked the line also carries an EFT block, and the builder
delivers every hull fitted with it. The builder copies the block or buys it
in Jita; the site only needs its m3. Named and LP items are allowed; the
fit's contents are not priced and not checked against the produced-only
list.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from eveuniverse.models import EveType

from fittings.eft import parse_eft_header, parse_eft_items
from market.helpers.fitting_buy_custom import normalize_eft, resolve_custom_fit

logger = logging.getLogger(__name__)


@dataclass
class OrderFitting:
    """An EFT block for a line, checked or read back from the line."""

    eft: str = ""
    fit_name: str = ""
    # m3 of everything in the fitting, hull not counted, per hull.
    volume_m3: float = 0.0
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def _quantities(eft: str) -> dict[str, int]:
    """How many of each item the block holds, hull not counted. A loaded
    charge counts once per module line: the builder hands it in too."""
    out: dict[str, int] = {}
    for item in parse_eft_items(eft):
        out[item.name] = out.get(item.name, 0) + item.quantity
        if item.charge:
            out[item.charge] = out.get(item.charge, 0) + 1
    return out


def _read(eft: str) -> OrderFitting:
    """Name and m3 of a block whose names were already checked."""
    _, fit_name = parse_eft_header(eft)
    quantities = _quantities(eft)
    volumes = {
        name: packaged or unpackaged or 0
        for name, packaged, unpackaged in EveType.objects.filter(
            name__in=quantities
        ).values_list("name", "packaged_volume", "volume")
    }
    missing = set(quantities) - set(volumes)
    if missing:
        # A type renamed since the order was made: count the rest.
        logger.warning("Fitting names no longer match: %s", sorted(missing))
    volume = sum(
        volumes.get(name, 0) * qty for name, qty in quantities.items()
    )
    return OrderFitting(
        eft=eft, fit_name=fit_name or "", volume_m3=round(volume, 2)
    )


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

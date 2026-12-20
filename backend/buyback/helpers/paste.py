"""Parse EVE Online inventory / assets / multibuy paste into name + quantity."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.limits import MAX_PASTE_CHARS, MAX_PASTE_LINE_CHARS

_QTY_RE = re.compile(
    r"^([\d][\d,\.\s]*)\s*(?:x|×)?\s*$",
    re.IGNORECASE,
)
# EVE quantities are whole numbers. The client groups thousands with a comma
# (English), a dot (German) or a space (French/Russian): "1,234,567",
# "1.234.567", "1 234 567". A lone dot or comma group of three ("1.000") is
# grouped thousands, never a decimal.
_GROUPED_RE = re.compile(r"^\d{1,3}(?:([.,])\d{3})(?:\1\d{3})*$")
# A decimal tail ("12.5", "1,234.00", "1.234,50") is only a quantity when
# the fractional part is zero; otherwise the paste isn't a unit count.
_DECIMAL_RE = re.compile(
    r"^(\d{1,3}(?:,\d{3})*|\d+)\.(\d+)$|^(\d{1,3}(?:\.\d{3})*|\d+),(\d+)$"
)
_HEADER_HINTS = frozenset(
    {
        "item",
        "name",
        "type",
        "quantity",
        "qty",
        "volume",
        "group",
        "category",
        "total",
    }
)


@dataclass(frozen=True)
class PasteLine:
    name: str
    quantity: int
    raw: str


def _number_from_digits(text: str) -> int | None:
    """Whole quantity from a separator-grouped number, or None."""
    if text.isdigit():
        value = int(text)
        return value if value > 0 else None
    if _GROUPED_RE.match(text):
        value = int(re.sub(r"[.,]", "", text))
        return value if value > 0 else None
    decimal = _DECIMAL_RE.match(text)
    if not decimal:
        return None
    whole, fraction = (
        (decimal.group(1), decimal.group(2))
        if decimal.group(1) is not None
        else (decimal.group(3), decimal.group(4))
    )
    if fraction.strip("0"):
        # A fractional quantity is a misread, not something to round.
        return None
    value = int(re.sub(r"[.,]", "", whole))
    return value if value > 0 else None


def _parse_quantity(token: str) -> int | None:
    text = (token or "").strip()
    for space in ("\u00a0", "\u202f", "\u2009"):
        text = text.replace(space, " ")
    if not text:
        return None
    # Strip trailing units like "m3" / "m³" if someone pastes volume as qty.
    text = re.sub(r"\s*m[³3]\s*$", "", text, flags=re.IGNORECASE)
    match = _QTY_RE.match(text)
    digits = match.group(1) if match else text
    return _number_from_digits(digits.replace(" ", ""))


def _is_header(line: str) -> bool:
    lowered = line.strip().lower()
    if not lowered:
        return True
    tokens = re.split(r"[\t|]+", lowered)
    hits = sum(1 for t in tokens if t.strip() in _HEADER_HINTS)
    return hits >= 2


def parse_eve_paste(paste: str) -> list[PasteLine]:
    """Parse EVE inventory/assets/multibuy paste into name + quantity lines."""
    if not paste or not paste.strip():
        return []

    aggregated: dict[str, int] = {}
    raw_by_name: dict[str, str] = {}

    for raw_line in (
        paste[:MAX_PASTE_CHARS]
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .split("\n")
    ):
        line = raw_line.strip()
        # An item row is short; a longer line is skipped, which also keeps
        # the row patterns below from backtracking over a long run.
        if not line or len(line) > MAX_PASTE_LINE_CHARS or _is_header(line):
            continue

        name: str | None = None
        quantity: int | None = None

        if "\t" in line or "|" in line:
            parts = [p.strip() for p in re.split(r"[\t|]+", line) if p.strip()]
            if len(parts) >= 2:
                qty = _parse_quantity(parts[1])
                if qty is not None and not _parse_quantity(parts[0]):
                    name, quantity = parts[0], qty
                else:
                    qty0 = _parse_quantity(parts[0])
                    if qty0 is not None:
                        name, quantity = parts[1], qty0
                    elif qty is not None:
                        name, quantity = parts[0], qty
        else:
            m = re.match(
                r"^(?:(\d[\d,.]*)\s*[x×]\s*(.+)|(.+?)\s*[x×]\s*(\d[\d,.]*))$",
                line,
                re.IGNORECASE,
            )
            if m:
                if m.group(1) and m.group(2):
                    quantity = _parse_quantity(m.group(1))
                    name = m.group(2).strip()
                else:
                    name = m.group(3).strip()
                    quantity = _parse_quantity(m.group(4))
            else:
                m2 = re.match(r"^(.+?)\s+(\d[\d,.]*)$", line)
                if m2 and _parse_quantity(m2.group(2)) is not None:
                    name = m2.group(1).strip()
                    quantity = _parse_quantity(m2.group(2))

        if not name or quantity is None or quantity <= 0:
            continue

        aggregated[name] = aggregated.get(name, 0) + quantity
        raw_by_name.setdefault(name, line)

    return [
        PasteLine(name=name, quantity=qty, raw=raw_by_name[name])
        for name, qty in aggregated.items()
    ]

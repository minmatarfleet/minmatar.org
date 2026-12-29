"""Refuse items whose Jita price jumped: buyback would be left holding them."""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal

from eveonline.helpers.universe import type_ids_by_name
from industry.helpers.compressed_ore import ORE_BATCH_SIZE
from market.helpers.pricing import get_usual_prices_by_type_id

from buyback.helpers.accepted_items import ore_jita_buy_unit
from buyback.helpers.pricing import PricedLine, price_ore_line

# A price this far above its usual one is a jump: 20%.
PRICE_JUMP = Decimal("0.20")


@dataclass
class UsualPrices:
    """Usual Jita prices of a paste's items, and of what its ores refine to."""

    by_id: dict[int, Decimal]
    by_name: dict[str, Decimal]

    @classmethod
    def load(cls, type_ids: list[int], names: list[str]) -> UsualPrices:
        id_by_name = type_ids_by_name(names) if names else {}
        by_id = get_usual_prices_by_type_id([*type_ids, *id_by_name.values()])
        return cls(
            by_id=by_id,
            by_name={
                name: by_id[type_id]
                for name, type_id in id_by_name.items()
                if type_id in by_id
            },
        )

    def for_type(self, type_id: int) -> Decimal | None:
        return self.by_id.get(type_id)

    def for_ore(self, name: str, refine_rate: float) -> Decimal | None:
        """The lower of the ore's usual price and its minerals', like the
        price itself; the one that is known when the other isn't."""
        ore_unit = ore_jita_buy_unit(name, self.by_name)
        refined = price_ore_line(
            name=name,
            quantity=ORE_BATCH_SIZE,
            type_id=None,
            refine_rate=refine_rate,
            jita_share=1.0,
            mineral_buy_by_name=self.by_name,
            ore_unit_buy=ore_unit,
        )
        if refined.accepted and refined.jita_buy is not None:
            return Decimal(str(refined.jita_buy))
        return ore_unit


def refuse_price_jump(line: PricedLine, usual: Decimal | None) -> PricedLine:
    """The line, refused when its price is PRICE_JUMP or more above usual.
    With no usual price there is nothing to compare, so it stays."""
    if not line.accepted or not usual or line.jita_buy is None:
        return line
    jump = Decimal(str(line.jita_buy)) / usual - 1
    if jump < PRICE_JUMP:
        return line
    return replace(
        line,
        accepted=False,
        rate=None,
        unit_price=None,
        line_total=None,
        rate_reason=None,
        price_jump=float(jump),
        usual_price=round(float(usual), 2),
        reject_reason=(
            f"Jita price is {int(jump * 100)}% above its usual price, "
            "so buyback isn't buying it for now"
        ),
    )

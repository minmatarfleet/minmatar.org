"""What a pilot changed about a build, next to what the planner assumes."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from typing import Optional, Tuple

from industry.helpers.invention import AUTO, InventionSkills

# Where the finished item is sold.
STAGING = "staging"
JITA = "jita"
JITA_BUY = "jita_buy"

# (type id, name, quantity) of what a pilot has somewhere.
StockLine = Tuple[int, str, int]


@dataclass(frozen=True)
class ItemChoice:
    """One item to build. The defaults are a usual batch, invented the
    cheapest way or built from a researched blueprint."""

    type_id: int
    # None: a usual batch.
    quantity: Optional[int] = None
    # "auto", "none" or a decryptor's type id, for an invented item.
    decryptor: str = AUTO
    # The pilot's own blueprint or copy, in percent. Set, nothing is invented.
    me: Optional[int] = None
    te: Optional[int] = None
    # Look for the pilot's own blueprint when they didn't say. Only decides
    # what `own_blueprints` fills in below, so it isn't part of a cache key.
    use_own: bool = field(default=True, repr=False)
    # me and te are of a blueprint or copies the pilot has.
    owned: bool = False
    # Runs on each of those copies. None for an original.
    copy_runs: Optional[int] = None
    # How many of them. None for an original.
    copies: Optional[int] = None
    # Who invents it, the best skills by default.
    invention_skills: InventionSkills = InventionSkills()

    @property
    def own_blueprint(self) -> bool:
        return self.me is not None or self.te is not None


@dataclass(frozen=True)
class Refiner:
    """The skills and implant that refine the ore, the best ones by default.
    No character in it, so pilots with equal skills share an answer."""

    reprocessing: int = 5
    efficiency: int = 5
    # The lower of the two ore skills the planner's ores need.
    ore: int = 5
    # The implant's bonus as a fraction: 0.04 for an RX-804.
    implant: float = 0.0


@dataclass(frozen=True)
class BuildOptions:
    """The settings, and the parts the pilot decided on. They count for every
    item of the batch."""

    # STAGING, JITA (a sell order there) or JITA_BUY (to its buy orders). ""
    # sells where the item usually sells.
    sell_in: str = ""
    freight: bool = True
    buy_ore: bool = True
    max_job_hours: Optional[int] = None
    # What materials cost next to Jita sell: -5 is 5% under it.
    jita_percent: float = 0.0
    # None: the tax the refinery reported.
    refining_tax_percent: Optional[float] = None
    refiner: Refiner = Refiner()
    # Parts built or bought whatever is cheaper, sorted type ids.
    build: Tuple[int, ...] = ()
    buy: Tuple[int, ...] = ()
    # The pilot's own originals of parts: (product's type id, ME, TE).
    blueprints: Tuple[Tuple[int, int, int], ...] = ()
    # What the pilot has, per location key.
    stock: Tuple[Tuple[str, Tuple[StockLine, ...]], ...] = ()

    def stock_at(self, facility_key: str) -> Tuple[StockLine, ...]:
        return dict(self.stock).get(facility_key, ())

    def rounded(self) -> BuildOptions:
        """Percentages to one decimal, so near-equal ones share an answer."""
        tax = self.refining_tax_percent
        return replace(
            self,
            jita_percent=round(self.jita_percent, 1),
            refining_tax_percent=None if tax is None else round(tax, 1),
        )

    @property
    def material_factor(self) -> float:
        return 1 + self.jita_percent / 100

    @property
    def max_job_seconds(self) -> Optional[float]:
        return self.max_job_hours * 3600.0 if self.max_job_hours else None


def choice_key(*choices) -> str:
    """A cache key for choices made of the dataclasses above and plain
    values."""
    return hashlib.sha256(repr(choices).encode()).hexdigest()

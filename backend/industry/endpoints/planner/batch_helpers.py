"""What the build planner's endpoints share: reading the request and settling
who refines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from industry.endpoints.planner.schemas import BuildProfitRequestSchema
from industry.helpers.build_batch import BatchRequest
from industry.helpers.build_options import BuildOptions, ItemChoice, Refiner
from industry.helpers.refiners import (
    RefiningCharacter,
    own_refiners,
    pick_refiner,
)


@dataclass(frozen=True)
class PlannerRequest:
    batch: BatchRequest
    own: List[RefiningCharacter]
    # None counts with the best skills.
    picked: Optional[RefiningCharacter]

    @property
    def refiner_id(self) -> Optional[int]:
        return self.picked.character.character_id if self.picked else None


def read_batch(user, payload: BuildProfitRequestSchema) -> PlannerRequest:
    """Raises ValueError for a list we don't take."""
    own = own_refiners(user) if payload.settings.buy_ore else []
    picked = (
        pick_refiner(user, own, payload.refiner)
        if payload.settings.buy_ore
        else None
    )
    batch = BatchRequest(
        items=tuple(ItemChoice(**item.dict()) for item in payload.items),
        options=BuildOptions(
            **payload.settings.dict(),
            refiner=picked.refiner if picked else Refiner(),
            build=tuple(sorted(set(payload.build) - set(payload.buy))),
            buy=tuple(sorted(set(payload.buy))),
        ).rounded(),
        location=payload.location.strip().lower(),
        with_inventions=payload.with_inventions,
    )
    return PlannerRequest(batch=batch.checked(), own=own, picked=picked)

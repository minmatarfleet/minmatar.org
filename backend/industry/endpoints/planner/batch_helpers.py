"""What the build planner's endpoints share: reading the request and settling
who refines and what the pilot already has."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from industry.endpoints.planner.schemas import BuildProfitRequestSchema
from industry.helpers.build_batch import (
    MAX_ITEMS,
    BatchRequest,
    build_tree,
)
from industry.helpers.build_options import BuildOptions, ItemChoice, Refiner
from industry.helpers.own_blueprints import (
    OwnBlueprint,
    enough_of,
    own_blueprints,
    part_blueprints,
    with_own_blueprint,
    with_own_skills,
)
from industry.helpers.own_stock import own_stock
from industry.helpers.refiners import (
    RefiningCharacter,
    own_refiners,
    pick_refiner,
)
from industry.helpers.stored_data import stored_data


@dataclass(frozen=True)
class PlannerRequest:
    batch: BatchRequest
    own: List[RefiningCharacter]
    # None counts with the best skills.
    picked: Optional[RefiningCharacter]
    # The pilot's blueprint, or copies, of the items they have enough of.
    blueprints: Dict[int, OwnBlueprint]

    @property
    def refiner_id(self) -> Optional[int]:
        return self.picked.character.character_id if self.picked else None


def _with_own(user, choices: List[ItemChoice]) -> tuple:
    """(the items, the parts' blueprints, the items' own blueprints) with what
    the pilot has."""
    if not getattr(user, "is_authenticated", False) or len(choices) > (
        MAX_ITEMS
    ):
        return tuple(choices), (), {}
    with stored_data():
        trees = [build_tree(choice.type_id) for choice in choices]
        owned = own_blueprints(
            user, (blueprint for tree in trees for blueprint in tree.values())
        )
        found = {}
        for choice, tree in zip(choices, trees):
            best = enough_of(choice, owned.get(tree.get(choice.type_id), []))
            if best is not None:
                found[choice.type_id] = best
        items = tuple(
            with_own_skills(
                user, with_own_blueprint(choice, found.get(choice.type_id))
            )
            for choice in choices
        )
    return items, part_blueprints(trees, owned), found


def read_batch(user, payload: BuildProfitRequestSchema) -> PlannerRequest:
    """Raises ValueError for a list we don't take."""
    own = own_refiners(user) if payload.settings.buy_ore else []
    picked = (
        pick_refiner(user, own, payload.refiner)
        if payload.settings.buy_ore
        else None
    )
    settings = payload.settings.dict()
    stock = own_stock(user) if settings.pop("use_stock") else ()
    items, parts, found = _with_own(
        user, [ItemChoice(**item.dict()) for item in payload.items]
    )
    batch = BatchRequest(
        items=items,
        options=BuildOptions(
            **settings,
            blueprints=parts,
            stock=stock,
            refiner=picked.refiner if picked else Refiner(),
            build=tuple(sorted(set(payload.build) - set(payload.buy))),
            buy=tuple(sorted(set(payload.buy))),
        ).rounded(),
        location=payload.location.strip().lower(),
        with_inventions=payload.with_inventions,
    )
    return PlannerRequest(
        batch=batch.checked(), own=own, picked=picked, blueprints=found
    )

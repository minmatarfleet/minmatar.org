"""GET "" - every reaction priced at an alliance refinery (public)."""

from typing import Optional

from ninja import Query

from industry.endpoints.reactions.schemas import (
    ReactionMode,
    ReactionPlanResponse,
    ReactionPlanSlotResponse,
    ReactionRefineryResponse,
    ReactionRowResponse,
    ReactionsResponse,
)
from industry.helpers.reaction_plan import SLOTS, plan_slots, ranked_rows
from industry.models import IndustryReactionSnapshot

PATH = ""
METHOD = "get"
ROUTE_SPEC = {
    "summary": (
        "Every reaction priced at an alliance refinery from the hourly "
        "snapshot, with each refinery's 11-slot plan (public)"
    ),
    "response": {200: ReactionsResponse},
}


def get_reactions(
    request,
    refinery: Optional[int] = Query(None),
    mode: ReactionMode = Query("sell"),
):
    snapshots = list(IndustryReactionSnapshot.objects.all())
    if not snapshots:
        return ReactionsResponse(
            mode=mode,
            generated_at=None,
            history_to=None,
            refinery_id=None,
            refineries=[],
            plan=None,
            rows=[],
        )
    plans = {s.location_id: plan_slots(s.rows, mode) for s in snapshots}
    snapshots.sort(
        key=lambda s: (-plans[s.location_id].typical_isk_per_day, s.name)
    )
    current = next(
        (s for s in snapshots if s.location_id == refinery), snapshots[0]
    )
    plan = plans[current.location_id]
    return ReactionsResponse(
        mode=mode,
        generated_at=current.generated_at,
        history_to=current.history_to,
        refinery_id=current.location_id,
        refineries=[
            ReactionRefineryResponse(
                location_id=s.location_id,
                name=s.name,
                solar_system_name=s.solar_system_name,
                structure=s.structure,
                cost_index=s.cost_index,
                system_cost_bonus=s.system_cost_bonus,
                facility_tax=s.facility_tax,
                isk_per_day=round(plans[s.location_id].isk_per_day),
                typical_isk_per_day=round(
                    plans[s.location_id].typical_isk_per_day
                ),
                generated_at=s.generated_at,
            )
            for s in snapshots
        ],
        plan=ReactionPlanResponse(
            slots_total=SLOTS,
            slots_used=plan.slots_used,
            isk_per_day=round(plan.isk_per_day),
            typical_isk_per_day=round(plan.typical_isk_per_day),
            input_capital=round(plan.input_capital),
            slots=[
                ReactionPlanSlotResponse(
                    type_id=slot.type_id,
                    name=slot.name,
                    slots=slot.slots,
                    isk_per_day=round(slot.isk_per_day),
                )
                for slot in plan.slots
            ],
        ),
        rows=[
            ReactionRowResponse(**row)
            for row in ranked_rows(current.rows, mode, plan)
        ],
    )

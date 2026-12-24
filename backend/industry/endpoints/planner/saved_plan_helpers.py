"""What the saved plan endpoints share."""

from typing import Optional

from industry.helpers.saved_plans import describe_stage, open_plans
from industry.models import SavedBuildPlan

NOT_FOUND = "That plan is finished or deleted"


def find_plan(user, plan_id: int, **options) -> Optional[SavedBuildPlan]:
    """One of the caller's own open plans."""
    plans = open_plans(user)
    if options.get("lock"):
        plans = plans.select_for_update()
    else:
        plans = plans.select_related("user")
    return plans.filter(pk=plan_id).first()


def plan_response(plan: SavedBuildPlan, stage: Optional[int] = None) -> dict:
    described, current = describe_stage(plan, stage)
    return {**described, "current": current}

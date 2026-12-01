"""GET /{fitting_id}/skill-plan - Minimum and Optimal skill plans for a fit."""

from typing import List, Literal

from pydantic import BaseModel

from app.errors import ErrorResponse
from fittings.fleet_role import FleetRole
from fittings.models import EveFitting

PATH = "{int:fitting_id}/skill-plan"
METHOD = "get"


class SkillPlanSkill(BaseModel):
    skill_id: int
    name: str
    level: int
    group: Literal["fly", "fit", "core_skillset", "support", "prerequisite"]


class SkillPlanTier(BaseModel):
    days: float
    skills: List[SkillPlanSkill]
    eve_text: str


class FittingSkillPlanResponse(BaseModel):
    """A fit's skill plan from a new character."""

    fitting_id: int
    fitting_name: str
    ship_id: int
    fleet_role: FleetRole | None = None
    core_skillset: str | None = None
    minimum: SkillPlanTier
    optimal: SkillPlanTier


ROUTE_SPEC = {
    "response": {200: FittingSkillPlanResponse, 404: ErrorResponse},
    "summary": "Skill plan for a fitting",
    "description": (
        "Minimum (fly and fit it, core support skills, the alliance core "
        "skillset) and Optimal (the further levels worth training), in an "
        "order EVE accepts, from a new character."
    ),
}


def get_fitting_skill_plan(request, fitting_id: int):
    # Imported here: capabilities imports fittings models at load.
    from capabilities.skill_plan import (  # pylint: disable=import-outside-toplevel
        fitting_skill_plan,
    )

    fitting = EveFitting.objects.filter(id=fitting_id).first()
    if fitting is None:
        return 404, ErrorResponse(detail=f"Fitting not found: {fitting_id}")
    plan = fitting_skill_plan(fitting)
    if plan is None:
        return 404, ErrorResponse(
            detail=f"No skill plan for fitting {fitting_id} yet."
        )
    return plan

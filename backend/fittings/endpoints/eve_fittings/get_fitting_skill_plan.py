"""GET /{fitting_id}/skill-plan - Minimum and Optimal skill plans for a fit."""

from typing import List, Literal

from pydantic import BaseModel

from app.errors import ErrorResponse
from authentication import AuthLenient
from fittings.fleet_role import FleetRole
from fittings.models import EveFitting

PATH = "{int:fitting_id}/skill-plan"
METHOD = "get"


class SkillPlanSkill(BaseModel):
    skill_id: int
    name: str
    # The level the pilot is at; 0 for the plan from no skills.
    have: int = 0
    level: int
    group: Literal["fly", "fit", "core_skillset", "support", "prerequisite"]


class SkillPlanTier(BaseModel):
    days: float
    # Skill points every level of the tier takes together.
    sp: int
    skills: List[SkillPlanSkill]
    eve_text: str


class PilotSkillPlan(BaseModel):
    """What is left of the plan for one of the viewer's characters."""

    character_id: int
    name: str
    minimum: SkillPlanTier
    optimal: SkillPlanTier


class FittingSkillPlanResponse(BaseModel):
    """A fit's skill plan from no skills, and what a pilot has left of it."""

    fitting_id: int
    fitting_name: str
    ship_id: int
    fleet_role: FleetRole | None = None
    core_skillset: str | None = None
    minimum: SkillPlanTier
    optimal: SkillPlanTier
    # None signed out, or when the site has no skills for the pilot.
    pilot: PilotSkillPlan | None = None


ROUTE_SPEC = {
    "auth": AuthLenient(),
    "response": {200: FittingSkillPlanResponse, 404: ErrorResponse},
    "summary": "Skill plan for a fitting",
    "description": (
        "Minimum (fly and fit it, core support skills, the alliance core "
        "skillset) and Optimal (the further levels worth training), in an "
        "order EVE accepts, from no skills. Signed in, `pilot` is what one "
        "of your characters (`character_id`, the main when left out) still "
        "has to train."
    ),
}


def get_fitting_skill_plan(
    request, fitting_id: int, character_id: int | None = None
):
    # Imported here: capabilities imports fittings models at load.
    from capabilities.skill_plan import (  # pylint: disable=import-outside-toplevel
        fitting_skill_plan,
        pilot_plan,
    )
    from fittings.helpers.pilot_fit import (  # pylint: disable=import-outside-toplevel
        viewer_character,
    )

    fitting = EveFitting.objects.filter(id=fitting_id).first()
    if fitting is None:
        return 404, ErrorResponse(detail=f"Fitting not found: {fitting_id}")
    plan = fitting_skill_plan(fitting)
    if plan is None:
        return 404, ErrorResponse(
            detail=f"No skill plan for fitting {fitting_id} yet."
        )
    character = viewer_character(request.user, character_id)
    return {
        **plan,
        "pilot": pilot_plan(plan, character) if character else None,
    }

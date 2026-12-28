"""GET /{fitting_id}/check - does the fit go together with your skills."""

from typing import List

from pydantic import BaseModel

from app.errors import ErrorResponse
from authentication import AuthLenient
from fittings.models import EveFitting

PATH = "{int:fitting_id}/check"
METHOD = "get"


class FitCheckCharacter(BaseModel):
    character_id: int
    name: str


class FitCheckSkill(BaseModel):
    skill_id: int
    name: str
    have: int
    need: int


class FitCheckModule(BaseModel):
    """What one copy of a fitted module takes on this pilot's ship."""

    type_id: int
    cpu: float
    power: float


class FitCheckSwap(BaseModel):
    """One kind of module to replace, every copy of it."""

    type_id: int
    name: str
    substitute_id: int
    substitute_name: str
    count: int
    # What the swap saves on this pilot's ship, all copies together.
    cpu: float
    power: float


class PilotFitCheckResponse(BaseModel):
    # False when it can't be checked, such as a structure's fit.
    checked: bool
    # Whose skills. None: every skill at V.
    character_id: int | None = None
    # The viewer's characters to choose from, the main first.
    characters: List[FitCheckCharacter]
    fits: bool = False
    # Has the skills for the hull and every module.
    can_use: bool = False
    cpu_used: float = 0
    cpu_output: float = 0
    power_used: float = 0
    power_output: float = 0
    modules: List[FitCheckModule] = []
    missing_skills: List[FitCheckSkill] = []
    training_days: float = 0
    # False when it is over with every skill at V as well.
    trainable: bool = True
    # The fewest modules to change so it fits now; empty when none do.
    swaps: List[FitCheckSwap] = []
    eft_with_swaps: str | None = None


ROUTE_SPEC = {
    "auth": AuthLenient(),
    "response": {200: PilotFitCheckResponse, 404: ErrorResponse},
    "summary": "Whether a fitting fits with your skills",
    "description": (
        "CPU, power grid and module skills with one of your characters' "
        "skills (`character_id`, the main when left out), what to train and "
        "the fewest module swaps that make it fit. Signed out, every skill "
        "is at V."
    ),
}


def get_fitting_check(
    request, fitting_id: int, character_id: int | None = None
):
    # Imported here: capabilities imports fittings models at load.
    from fittings.helpers.pilot_fit import (  # pylint: disable=import-outside-toplevel
        fit_check,
    )

    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, ErrorResponse(detail=f"Fitting not found: {fitting_id}")
    return fit_check(fitting, request.user, character_id)

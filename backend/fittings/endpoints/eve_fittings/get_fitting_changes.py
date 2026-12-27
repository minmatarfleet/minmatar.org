"""GET /{fitting_id}/changes - what changed in a fit, when and by whom."""

from datetime import date
from typing import List, Literal

from pydantic import BaseModel

from app.errors import ErrorResponse
from fittings.helpers.fitting_history import fitting_history
from fittings.models import EveFitting

PATH = "{int:fitting_id}/changes"
METHOD = "get"


class FittingChangeItem(BaseModel):
    type_id: int | None = None
    name: str
    count: int


class FittingChangeSwap(BaseModel):
    # A null side is an empty slot when in_slot, else nothing was there.
    in_slot: bool
    old: FittingChangeItem | None = None
    new: FittingChangeItem | None = None


class FittingChangeRefit(BaseModel):
    name: str
    change: Literal["added", "changed", "removed"]


class FittingChangePilot(BaseModel):
    character_id: int
    name: str


class FittingChange(BaseModel):
    """One person's changes on one day (EVE time)."""

    date: date
    # Their main character. None when nobody was recorded.
    pilot: FittingChangePilot | None = None
    notes: List[str]
    new_name: str | None = None
    description: Literal["changed", "removed"] | None = None
    # EVE's group names of the modules that changed, in slot order.
    groups: List[str]
    modules: List[FittingChangeSwap]
    # What is carried, and other charges in modules that stayed.
    cargo: List[FittingChangeSwap]
    refits: List[FittingChangeRefit]


class FittingChanges(BaseModel):
    # Newest first.
    changes: List[FittingChange]
    # Set when the fit is older than the history.
    kept_since: date | None = None


ROUTE_SPEC = {
    "response": {200: FittingChanges, 404: ErrorResponse},
    "summary": "What changed in a fitting",
    "description": (
        "One row per person and day, newest first, with each module from "
        "old to new. Public. The full versions are at /history, for "
        "proposers."
    ),
}


def get_fitting_changes(request, fitting_id: int):
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, ErrorResponse(detail=f"Fitting not found: {fitting_id}")
    return fitting_history(fitting)

from typing import List

from pydantic import BaseModel, Field

from fittings.capital_order import CapitalOrder
from fittings.fleet_role import FleetRole
from fittings.variant import DoctrineVariant
from app.limits import (
    MAX_DESCRIPTION_CHARS,
    MAX_FITTING_CHARS,
    MAX_NOTE_CHARS,
)


class DiffLineResponse(BaseModel):
    kind: str
    text: str


class FieldDiffResponse(BaseModel):
    field: str
    label: str
    lines: List[DiffLineResponse]


class ChangeRequestResponse(BaseModel):
    """A doctrine or fitting change request with its diff against live data."""

    kind: str
    id: int
    target_id: int
    target_name: str
    status: str
    tier: str
    change_kind: str
    submitted_by: str | None
    submitted_at: str
    reviewed_by: str | None
    reviewed_at: str | None
    review_note: str
    submit_note: str = ""
    # "assistant" when an AI assistant proposed it for `submitted_by`.
    submitted_via: str = "site"
    can_review: bool
    can_cancel: bool
    diffs: List[FieldDiffResponse]


class FitCheckResponse(BaseModel):
    """Whether a proposed fit goes together at all skills V."""

    fits: bool
    # What runs short: high_slots, mid_slots, low_slots, rig_slots, turrets,
    # launchers, rig_size (made for another hull size), cpu, power,
    # calibration, drones.
    problems: List[str]
    cpu_used: float
    cpu_output: float
    power_used: float
    power_output: float
    calibration_used: float
    calibration_output: float


class ChangeRequestDetailResponse(ChangeRequestResponse):
    """One request, with the engine's check of the fit it proposes."""

    # None when there is no fit to check, or it can't be checked.
    fit_check: FitCheckResponse | None = None


class ChangePreviewResponse(BaseModel):
    """Diff of a proposed edit. `request` is set once it was submitted."""

    diffs: List[FieldDiffResponse]
    request: ChangeRequestResponse | None = None
    applied: bool = False


class FittingChangeRequest(BaseModel):
    eft_format: str = Field(max_length=MAX_FITTING_CHARS)
    description: str = Field(max_length=MAX_DESCRIPTION_CHARS)
    tags: List[str] = Field(max_length=50)
    note: str = Field(default="", max_length=MAX_NOTE_CHARS)
    preview: bool = False


# Fitting id to the Fleet Roles guide it is under, for the fits whose role
# isn't the one their modules give. The whole set: a fit left out goes back
# to its modules' role. None keeps the roles as they are.
FleetRoleChoices = dict[int, FleetRole] | None

# Fitting id to its place in the order, for the capitals that have one.
# The same rules: the whole set, and None keeps it as it is.
CapitalOrderChoices = dict[int, CapitalOrder] | None

# Location id to the variant its fleets start on. A location left out keeps its own.
DefaultVariantChoices = dict[int, DoctrineVariant] | None


class DoctrineCompositionRequest(BaseModel):
    primary: List[int] = []
    secondary: List[int] = []
    support: List[int] = []
    utility: List[int] = []
    alts: List[int] = []
    capitals: List[int] = []


class DoctrineChangeRequestBody(BaseModel):
    name: str = Field(max_length=255)
    type: str = Field(max_length=64)
    description: str = Field(max_length=MAX_DESCRIPTION_CHARS)
    composition: DoctrineCompositionRequest
    fleet_roles: FleetRoleChoices = None
    capital_order: CapitalOrderChoices = None
    # Whether it has a Navy and an Open variant. None keeps it as it is.
    navy_variant: bool | None = None
    default_variants: DefaultVariantChoices = None
    # Its Navy ships, when it has a Navy variant; composition is Open's then.
    # None keeps them, or starts them from composition when it is turned on.
    navy_composition: DoctrineCompositionRequest | None = None
    navy_fleet_roles: FleetRoleChoices = None
    # None keeps the doctrine's current state (older clients send nothing).
    retired: bool | None = None
    note: str = Field(default="", max_length=MAX_NOTE_CHARS)
    preview: bool = False


class ReviewRequest(BaseModel):
    action: str = Field(max_length=32)
    review_note: str = Field(default="", max_length=MAX_NOTE_CHARS)


class RestoreBody(BaseModel):
    note: str = Field(default="", max_length=1000)


class HistoryVersionResponse(BaseModel):
    """One version of a fitting or doctrine: who made it, how and why."""

    id: int
    version_id: str
    # Counts up from 1 per fitting or doctrine.
    number: int
    created_at: str
    name: str
    # request, direct, admin, system, outside, baseline or legacy.
    source: str
    actor: str
    # Who proposed the change request it came from.
    proposed_by: str
    note: str
    # What this version changed from the one before.
    changes: List[FieldDiffResponse]
    # What restoring it would change now.
    diffs: List[FieldDiffResponse]

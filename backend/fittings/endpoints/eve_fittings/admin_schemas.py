"""Request and response schemas for fitting administration and proposals."""

from typing import List, Literal

from pydantic import BaseModel, Field

from fittings.endpoints.change_requests.schemas import ChangeRequestResponse
from fittings.helpers.fitting_specs import (
    MAX_DESCRIPTION_LENGTH,
    MAX_EFT_LENGTH,
    MAX_NAME_LENGTH,
    MAX_NOTE_LENGTH,
    MAX_POD_LENGTH,
)

EftText = Field(max_length=MAX_EFT_LENGTH)


class RefitInput(BaseModel):
    """A refit of the fitting. Its name is the EFT header's."""

    eft_format: str = Field(max_length=MAX_EFT_LENGTH)
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)


class SubstitutionInput(BaseModel):
    preferred_module_id: int
    substitute_module_id: int
    notes: str = Field(default="", max_length=255)


class FittingAdminBody(BaseModel):
    """A whole fitting, as the admin editor saves it.

    ``None`` leaves pods, refits, substitutions and tags as they are; a
    list replaces them.
    """

    eft_format: str = Field(max_length=MAX_EFT_LENGTH)
    name: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)
    tags: List[str] | None = None
    minimum_pod: str | None = Field(default=None, max_length=MAX_POD_LENGTH)
    recommended_pod: str | None = Field(
        default=None, max_length=MAX_POD_LENGTH
    )
    pod_ids: List[int] | None = None
    refits: List[RefitInput] | None = None
    substitutions: List[SubstitutionInput] | None = None


class SkillOverrideInput(BaseModel):
    skill_id: int
    action: Literal["set_level", "exclude"] = "set_level"
    tier: Literal["required", "core", "optimal"] = "core"
    level: int = Field(default=0, ge=0, le=5)
    note: str = Field(default="", max_length=255)


class SkillOverridesBody(BaseModel):
    overrides: List[SkillOverrideInput] = Field(max_length=200)
    # None keeps the fleet job; "" clears it (classified automatically).
    capability: str | None = Field(default=None, max_length=32)


class SkillOverrideResponse(BaseModel):
    skill_id: int
    skill_name: str
    action: str
    tier: str
    level: int
    note: str


class RefitAdminResponse(BaseModel):
    id: int
    name: str
    eft_format: str
    description: str


class SubstitutionResponse(BaseModel):
    preferred_module_id: int
    preferred_module_name: str
    substitute_module_id: int
    substitute_module_name: str
    notes: str


class FittingAdminResponse(BaseModel):
    """A fitting as the admin editor loads it."""

    id: int
    name: str
    ship_id: int
    eft_format: str
    description: str
    tags: List[str]
    minimum_pod: str
    recommended_pod: str
    pod_ids: List[int]
    refits: List[RefitAdminResponse]
    substitutions: List[SubstitutionResponse]
    skill_overrides: List[SkillOverrideResponse]
    capability: str
    retired: bool
    latest_version: str


class RetiredItemResponse(BaseModel):
    id: int
    name: str
    retired_at: str | None


class FittingProposalBody(BaseModel):
    """Propose a NEW fitting. The name comes from the EFT header unless set."""

    eft_format: str = Field(max_length=MAX_EFT_LENGTH)
    name: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)
    tags: List[str] = []
    note: str = Field(default="", max_length=MAX_NOTE_LENGTH)
    preview: bool = False


class RetireProposalBody(BaseModel):
    note: str = Field(default="", max_length=MAX_NOTE_LENGTH)


class RefitProposalBody(BaseModel):
    action: Literal["create", "update", "delete"]
    # Required for update and delete: a refit of this fitting.
    refit_id: int | None = None
    eft_format: str = Field(default="", max_length=MAX_EFT_LENGTH)
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)
    note: str = Field(default="", max_length=MAX_NOTE_LENGTH)


class SubstitutionProposalBody(BaseModel):
    action: Literal["add", "remove"]
    preferred_module_id: int
    substitute_module_id: int
    notes: str = Field(default="", max_length=255)


class ProposalResponse(BaseModel):
    """The change request a proposal created."""

    request: ChangeRequestResponse

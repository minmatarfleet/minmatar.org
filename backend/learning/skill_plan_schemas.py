"""Schemas for skill plan links, import and the pilot readiness views."""

from typing import Literal

from ninja import Field, Schema

from learning.manage_schemas import ManageSkillLine

IMPORT_TEXT_MAX = 20000


class ManageSkillPlanLinkRequest(Schema):
    """Link a plan to a doctrine (with a kind) or to one fitting."""

    kind: Literal["required", "recommended"] = "required"
    doctrine_id: int | None = None
    fitting_id: int | None = None


class ManageDoctrineSkillPlansRequest(Schema):
    """A doctrine's plans. A null id clears that slot."""

    required_plan_id: int | None = None
    recommended_plan_id: int | None = None


class ManageFittingSkillPlanRequest(Schema):
    plan_id: int | None = None


class ManageSkillImportRequest(Schema):
    text: str = Field(max_length=IMPORT_TEXT_MAX)


class ManageSkillImportError(Schema):
    line: int
    text: str
    reason: str


class ManageSkillImportPreview(Schema):
    skills: list[ManageSkillLine]
    errors: list[ManageSkillImportError]
    warnings: list[str]
    total_skill_points: int


class MissingSkill(Schema):
    name: str
    have: int
    need: int


class PlanCharacterProgress(Schema):
    character_id: int
    name: str
    progress: int
    ready: bool
    missing: list[MissingSkill]


class PlanProgress(Schema):
    plan_id: int
    name: str
    kind: str
    skill_count: int
    total_skill_points: int
    characters: list[PlanCharacterProgress]


class FlyCharacter(Schema):
    character_id: int
    name: str
    # False when the capability engine has not rated this character yet.
    rated: bool
    ready: bool
    unlocked: bool
    missing: list[MissingSkill]


class FittingFlyStatus(Schema):
    fitting_id: int
    name: str
    ship_id: int
    # What SRP pays for the hull. 0: not covered, or the viewer can't see SRP.
    srp_amount: int = 0
    plan: PlanProgress | None = None
    characters: list[FlyCharacter]


class DoctrineSkillPlans(Schema):
    doctrine_id: int
    name: str
    # The pilot's main is in the academy: they fly the Academy fits.
    academy: bool
    plans: list[PlanProgress]
    fittings: list[FittingFlyStatus]

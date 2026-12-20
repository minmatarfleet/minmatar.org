"""Schemas for the chief's membership queue, review pane and audit log."""

from typing import List, Optional

from pydantic import BaseModel


class MembershipQueueRowSchema(BaseModel):
    membership_id: int
    user_id: int
    character_id: Optional[int] = None
    character_name: str
    corporation_ticker: Optional[str] = None
    # Requests: when they applied. Members: approved. Inactive: left.
    since: str
    days: Optional[int] = None
    # qualified | unqualified (requests); active | unqualified (members);
    # inactive (former members).
    state: str


class MembershipQueueCountsSchema(BaseModel):
    requests: int
    requests_qualified: int
    requests_unqualified: int
    members: int
    members_active: int
    members_unqualified: int
    members_inactive: int


class MembershipQueueSchema(BaseModel):
    view: str
    rows: List[MembershipQueueRowSchema]
    # Only with ?with_counts=true: the page that shows one view needs none.
    counts: Optional[MembershipQueueCountsSchema] = None


class ReviewCharacterSchema(BaseModel):
    character_id: int
    character_name: str
    corporation_name: Optional[str] = None
    is_main: bool
    applied: bool
    skill_points: Optional[int] = None


class ReviewAssetSchema(BaseModel):
    type_id: int
    type_name: str
    character_name: str
    location_name: str
    counts: bool


class ReviewSkillSchema(BaseModel):
    skill_id: int
    skill_name: str
    minimum_level: int
    # One level per applied character, in skill_characters order.
    levels: List[int]


class ReviewRequirementSchema(BaseModel):
    requirement_id: int
    met: bool
    # The required hulls ("Naglfar or Hel"), and whether they must be on
    # staging.
    assets_title: Optional[str] = None
    assets_on_staging: bool = False
    assets: List[ReviewAssetSchema] = []
    assets_met: Optional[bool] = None
    assets_counted: int = 0
    asset_characters: int = 0
    skill_characters: List[str] = []
    skills: List[ReviewSkillSchema] = []
    skills_met: Optional[bool] = None
    skills_complete: List[int] = []


class ReviewTrialRequirementSchema(BaseModel):
    met: bool
    full_member_since: Optional[str] = None


class ReviewSignalSchema(BaseModel):
    signal: str
    tier: Optional[str] = None
    percentile: Optional[int] = None


class ReviewCompareSchema(BaseModel):
    # corporation, or alliance when the corp has too few full members.
    scope: str
    corporation_id: Optional[int] = None
    corporation_name: Optional[str] = None
    signals: List[ReviewSignalSchema]


class ReviewTrialSchema(BaseModel):
    started_at: str
    ended_at: Optional[str] = None
    promoted_by: Optional[str] = None
    days: int
    average_days: Optional[int] = None
    average_scope: Optional[str] = None
    weekly_fleets: List[int]
    doctrine_fleets: int
    helpful_fleets: int
    kills: int


class ReviewGroupActivitySchema(BaseModel):
    fleets: int
    fleets_tier: Optional[str] = None
    kills: int
    kills_tier: Optional[str] = None
    last_fleet_at: Optional[str] = None
    last_fleet_ship: Optional[str] = None


class MembershipEventSchema(BaseModel):
    id: int
    # applied | approved | denied | left | removed | inactive
    kind: str
    at: str
    by_name: Optional[str] = None
    by_self: bool = False
    reason: Optional[str] = None
    reason_label: Optional[str] = None
    message: Optional[str] = None
    reapply_after: Optional[str] = None


class MembershipReviewSchema(BaseModel):
    membership_id: int
    group_name: str
    # The note the Approve dialog starts from.
    welcome_note: str = ""
    status: str
    character_id: Optional[int] = None
    character_name: str
    corporation_id: Optional[int] = None
    corporation_name: Optional[str] = None
    corporation_joined_at: Optional[str] = None
    corporation_days: Optional[int] = None
    applied_at: str
    waiting_days: Optional[int] = None
    approved_at: Optional[str] = None
    member_days: Optional[int] = None
    characters: List[ReviewCharacterSchema]
    requirements: List[ReviewRequirementSchema]
    trial_requirement: Optional[ReviewTrialRequirementSchema] = None
    compare: Optional[ReviewCompareSchema] = None
    trial: Optional[ReviewTrialSchema] = None
    group_activity: Optional[ReviewGroupActivitySchema] = None
    history: List[MembershipEventSchema]


class AuditEventSchema(MembershipEventSchema):
    membership_id: int
    pilot_name: str
    pilot_character_id: Optional[int] = None

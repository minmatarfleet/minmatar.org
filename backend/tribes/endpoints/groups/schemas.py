from typing import Any, List, Optional
from pydantic import BaseModel


class CharacterRefSchema(BaseModel):
    character_id: int
    character_name: str = ""


class QualifyingAssetTypeSchema(BaseModel):
    type_id: int
    type_name: str = ""
    location_ids: List[int] = []


class QualifyingSkillSchema(BaseModel):
    skill_type_id: int
    skill_name: str = ""
    minimum_level: int = 5


class RequirementSchema(BaseModel):
    id: int
    # A superuser locked it: chiefs can't change or remove it.
    locked: bool = False
    asset_types: List[QualifyingAssetTypeSchema] = []
    qualifying_skills: List[QualifyingSkillSchema] = []


class TribeGroupRankSchema(BaseModel):
    id: int
    code: str
    name: str
    sort_order: int = 0
    # A superuser locked it: chiefs can't change or remove it.
    locked: bool = False


class AffiliationRefSchema(BaseModel):
    id: int
    name: str


class TribeGroupChiefSeatSchema(BaseModel):
    # The chief's home timezone (USTZ, EUTZ, AUTZ); empty when it isn't known,
    # the seat is open or the roster is hidden from the viewer.
    label: str = ""
    # Every timezone the chief plays in, home first.
    timezones: List[str] = []
    # Names the chief to swap or remove.
    user_id: Optional[int] = None
    # Empty when the seat is open, or the roster is hidden from the viewer.
    chief: Optional[CharacterRefSchema] = None
    is_open: bool = True
    # The viewer has a pending offer; set on the first open seat.
    has_volunteered: bool = False
    # The group's waiting offers, on its first open seat; only for viewers who
    # seat chiefs (the executor, the tribe chief, structure managers), else 0.
    offer_count: int = 0


class TribeGroupSchema(BaseModel):
    id: int
    tribe_id: int
    tribe_name: str
    code: str = ""
    name: str
    description: str
    content: str = ""
    discord_channel_id: Optional[int] = None
    # The longest-seated chief; ``chiefs`` has every one.
    chief: Optional[CharacterRefSchema] = None
    # Every chief, longest seated first, then one open seat for each chief the
    # group still wants (chief_target).
    chiefs: List[TribeGroupChiefSeatSchema] = []
    # How many chiefs the group wants; it can have more.
    chief_target: int = 0
    # Who the page shows as chief: the first chief, else the tribe chief, else
    # the alliance executor. Interim means the seat is open (Help wanted).
    acting_chief: Optional[CharacterRefSchema] = None
    chief_is_interim: bool = False
    # Viewer flags: the executor appoints; anyone may volunteer once per
    # group. Open seats beside filled ones take volunteers too.
    can_appoint_chief: bool = False
    # The viewer has tribes.structure.manage and can swap any seat's chief.
    can_set_chief: bool = False
    has_volunteered: bool = False
    # The viewer may volunteer for an open seat now: they can join the group
    # and have been an active member for 30 days or more.
    can_volunteer_chief: bool = False
    # For a member short of 30 days: when they may first volunteer.
    chief_volunteer_from: Optional[str] = None
    # The viewer's waiting offer, which they can withdraw.
    chief_offer_id: Optional[int] = None
    # The viewer seats chiefs directly: the tribe chief, or can_set_chief.
    can_seat_chief: bool = False
    is_active: bool
    member_count: int = 0
    requirements: List[RequirementSchema] = []
    ranks: List[TribeGroupRankSchema] = []
    required_token_type: Optional[str] = None
    require_off_trial: bool = False
    allowed_affiliations: List[AffiliationRefSchema] = []
    # Nobody applies: people who manage the group invite pilots instead.
    invite_only: bool = False
    # Always False while the group is invite only.
    can_apply: bool = False
    can_manage: bool = False
    roster_hidden: bool = False
    # Tribe publishing (docs/tribes/tribe-publishing.md). Viewer flags are
    # False for anonymous viewers.
    is_member: bool = False
    can_post: bool = False
    can_schedule_fleets: bool = False
    can_create_events: bool = False
    allow_alliance_posts: bool = True
    allow_open_fleets: bool = False
    posts_enabled: bool = True
    fleets_enabled: bool = True
    events_enabled: bool = True
    # A string: Discord ids don't fit a JavaScript number.
    effective_discord_channel_id: Optional[str] = None
    discord_role_name: Optional[str] = None


class TribeGroupReportSchema(BaseModel):
    """Town hall / member report for one tribe group."""

    group_id: int
    group_code: str
    group_name: str = ""
    view: str
    scope: str
    period: str
    period_start: str
    period_end: str
    generated_at: str
    manual: bool = False
    message: str = ""
    columns: List[str] = []
    rows: List[dict] = []
    totals: dict = {}


class TribeGroupRosterEntrySchema(BaseModel):
    """Public roster row — primary character only (no alts)."""

    user_id: int
    # For a chief's rank change (#3317).
    membership_id: Optional[int] = None
    primary_character_id: Optional[int] = None
    primary_character_name: str = ""
    corporation_id: Optional[int] = None
    corporation_name: Optional[str] = None
    rank_id: Optional[int] = None
    rank_code: Optional[str] = None
    rank_name: Optional[str] = None
    rank_sort_order: Optional[int] = None
    approved_at: Optional[str] = None


class TribeGroupGrowthSchema(BaseModel):
    months: List[dict]
    counts: List[int]


class TribeGroupShowcaseContributorSchema(BaseModel):
    character_id: Optional[int] = None
    character_name: str = ""
    metric_key: str = ""
    metric_value: Any = 0
    values: dict = {}


class TribeGroupShowcaseSchema(BaseModel):
    group_id: int
    group_code: str = ""
    group_name: str = ""
    period: str = ""
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    manual: bool = False
    # True while the first refresh is still running (manual is True too).
    warming: bool = False
    message: str = ""
    totals: dict = {}
    columns: List[str] = []
    contributors: List[TribeGroupShowcaseContributorSchema] = []
    highlights: dict = {}

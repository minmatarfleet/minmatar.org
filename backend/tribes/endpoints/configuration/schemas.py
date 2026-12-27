"""Bodies of the superuser configuration and chief tools endpoints."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from tribes.helpers.structure import DESCRIPTION_MAX


class AffiliationOptionSchema(BaseModel):
    id: int
    name: str


class GroupRulesSchema(BaseModel):
    # One of the ESI token types a group may ask for; null for none.
    required_token_type: Optional[str] = None
    require_off_trial: bool = False
    # Empty uses the tribes.apply affiliations.
    allowed_affiliation_ids: List[int] = []
    invite_only: bool = False
    posts_enabled: bool = True
    fleets_enabled: bool = True
    events_enabled: bool = True
    allow_open_fleets: bool = False
    allow_alliance_posts: bool = True
    roster_hidden: bool = False


class GroupRulesPatch(BaseModel):
    """Every field optional; left out means unchanged. null clears the
    token type."""

    required_token_type: Optional[str] = Field(default=None, max_length=40)
    require_off_trial: Optional[bool] = None
    allowed_affiliation_ids: Optional[List[int]] = Field(
        default=None, max_length=50
    )
    invite_only: Optional[bool] = None
    posts_enabled: Optional[bool] = None
    fleets_enabled: Optional[bool] = None
    events_enabled: Optional[bool] = None
    allow_open_fleets: Optional[bool] = None
    allow_alliance_posts: Optional[bool] = None
    roster_hidden: Optional[bool] = None


class GrantSchema(BaseModel):
    code: str
    label: str
    description: str = ""
    granted: bool
    # False until sync_pilot_features has created the feature row.
    available: bool = True


class GrantIn(BaseModel):
    code: str = Field(max_length=64)
    granted: bool


class GroupConfigSchema(BaseModel):
    group_id: int
    rules: GroupRulesSchema
    grants: List[GrantSchema]
    # Only superusers may change grants; staff see them read-only.
    can_grant: bool = False
    affiliations: List[AffiliationOptionSchema]
    token_types: List[str]


class LockIn(BaseModel):
    locked: bool


class LockOut(BaseModel):
    id: int
    locked: bool


class TribeSettingsPatch(BaseModel):
    """A tribe's description and Discord channel or server; every field
    optional. null clears a channel or server."""

    description: Optional[str] = Field(
        default=None, max_length=DESCRIPTION_MAX
    )
    discord_channel_id: Optional[int] = None
    discord_guild_id: Optional[int] = None


class TribeSettingsSchema(BaseModel):
    tribe_id: int
    description: str
    discord_channel_id: Optional[int] = None
    discord_guild_id: Optional[int] = None


class GroupAboutPatch(BaseModel):
    description: Optional[str] = Field(
        default=None, max_length=DESCRIPTION_MAX
    )
    # Markdown; the site renders it escaped.
    content: Optional[str] = Field(default=None, max_length=20000)


class GroupAboutSchema(BaseModel):
    group_id: int
    description: str
    content: str


class StepDownIn(BaseModel):
    # The pilot to put forward; they become a pending offer, never a chief.
    successor_user_id: Optional[int] = None


class StepDownOut(BaseModel):
    stepped_down: bool = True
    # The nomination waiting for the executor, when one was made.
    nominated_user_id: Optional[int] = None


class ConfigChangeSchema(BaseModel):
    id: int
    created_at: datetime
    user_name: str
    action: str
    summary: str
    tribe_id: Optional[int] = None
    tribe_group_id: Optional[int] = None
    before: dict = {}
    after: dict = {}


class ConfigLogSchema(BaseModel):
    total: int
    changes: List[ConfigChangeSchema]

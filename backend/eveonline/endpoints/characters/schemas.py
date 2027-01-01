"""Shared response/request schemas for character endpoints."""

import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class BasicCharacterResponse(BaseModel):
    character_id: int
    character_name: str


class PrimaryCharacterResponse(BasicCharacterResponse):
    # The main's alliance in game, when it has one (pre-fills forms, #3225).
    alliance_id: Optional[int] = None
    alliance_name: Optional[str] = None


class CharacterResponse(BasicCharacterResponse):
    primary_character_id: Optional[int] = None
    primary_character_name: Optional[str] = None


class CharacterSkillsetResponse(BaseModel):
    name: str
    progress: float
    missing_skills: List[str]


class CharacterAssetResponse(BaseModel):
    type_id: int
    type_name: str
    location_id: int
    location_name: str


class UserCharacter(BaseModel):
    character_id: int
    character_name: str
    is_primary: bool
    corp_id: Optional[int] = None
    corp_name: Optional[str] = None
    alliance_id: Optional[int] = None
    alliance_name: Optional[str] = None
    esi_token: Optional[str] = None
    token_status: Optional[str] = None
    flags: List[str] = []
    # The character they fly in their other group (docs/dual-citizens.md).
    is_dual_citizen: bool = False


class UserCharacterResponse(BaseModel):
    user_id: int
    user_name: str
    discord_id: str
    characters: List[UserCharacter]


class CharacterTokenInfo(BaseModel):
    id: str
    created: datetime.datetime
    expires: datetime.datetime
    can_refresh: bool
    owner_hash: str
    scopes: List[str]
    # Token groups (preferred): groups requested for the character and groups this token satisfies.
    requested_groups: List[str] = []
    actual_groups: List[str] = []
    requested_count: int
    actual_count: int
    token_state: str
    # Deprecated: use requested_groups / actual_groups instead.
    requested_level: str = Field(default="", deprecated=True)
    actual_level: str = Field(default="", deprecated=True)


class CharacterTagResponse(BaseModel):
    id: int
    title: str
    description: str
    image_name: Optional[str] = None


class CharacterRolesResponse(BasicCharacterResponse):
    is_primary: bool
    role_ids: List[int]
    # Nobody has changed the roles since they were filled in from skills.
    filled_from_skills: bool

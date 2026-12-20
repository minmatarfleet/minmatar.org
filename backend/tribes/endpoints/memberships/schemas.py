from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class MembershipCharacterSchema(BaseModel):
    id: int
    character_id: int
    character_name: str
    committed_at: Optional[str] = None
    left_at: Optional[str] = None
    # Requirement qualification (for chief viewing members).
    qualifies: Optional[bool] = None
    missing_skills: Optional[bool] = None
    missing_assets: Optional[bool] = None
    missing_token: Optional[bool] = None


class MembershipSchema(BaseModel):
    id: int
    user_id: int
    tribe_group_id: int
    tribe_group_name: str
    tribe_id: int
    status: str
    rank_id: Optional[int] = None
    rank_code: Optional[str] = None
    rank_name: Optional[str] = None
    inactive_reason: Optional[str] = None
    requirement_snapshot: Optional[Dict[str, Any]] = None
    created_at: str
    approved_by_id: Optional[int] = None
    approved_at: Optional[str] = None
    left_at: Optional[str] = None
    # Primary character for the membership's user (always present when available).
    primary_character_id: Optional[int] = None
    primary_character_name: str = ""
    # A chief's latest decline or removal: when the pilot may apply again
    # (null once it has passed), the reason and the chief's message.
    reapply_after: Optional[str] = None
    decision_reason: Optional[str] = None
    decision_reason_label: Optional[str] = None
    decision_message: Optional[str] = None
    decided_at: Optional[str] = None
    decided_by_name: Optional[str] = None
    # Committed characters (alts) in the group; only populated when viewer has permission.
    characters: List[MembershipCharacterSchema] = []


def optional_body(request, schema):
    """The request's JSON body as ``schema``, or its defaults when the body
    is empty (older callers post nothing). Returns (payload, error)."""
    if not request.body or request.content_type != "application/json":
        return schema(), None
    try:
        return schema.model_validate_json(request.body), None
    except ValueError as error:
        return None, str(error).splitlines()[0]


def body_spec(schema) -> dict:
    """openapi_extra documenting an optional JSON body."""
    return {
        "requestBody": {
            "required": False,
            "content": {
                "application/json": {"schema": schema.model_json_schema()}
            },
        }
    }


class ApproveMembershipRequest(BaseModel):
    """The welcome note sent with the approval DM. Left out, the group's
    default note is sent."""

    note: Optional[str] = None


class DenyMembershipRequest(BaseModel):
    """Why, what to tell the pilot, and how many days before they may
    apply again (0, 7, 14, 30 or 90)."""

    reason: str = ""
    message: str = ""
    cooldown_days: int = 0


class ApplyToGroupRequest(BaseModel):
    character_ids: List[int]


class AddCharacterRequest(BaseModel):
    character_id: int


class RequirementQualificationSchema(BaseModel):
    """Per-requirement qualification result for one character."""

    requirement_id: str
    display: str
    met: bool
    detail: str


class AvailableCharacterSchema(BaseModel):
    """User character with qualification status for a group's requirements."""

    character_id: int
    character_name: str
    qualifies: bool
    requirements: List[RequirementQualificationSchema] = []
    # When qualifies is False: what they're missing (for simple UI message).
    missing_skills: bool = False
    missing_assets: bool = False
    # True when the group requires an ESI token type the character lacks.
    missing_token: bool = False


class RefreshAvailableCharacterRequest(BaseModel):
    """Request body for POST characters-available/refresh."""

    character_id: int

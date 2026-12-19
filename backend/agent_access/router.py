"""The signed-in member's own AI assistants (account settings).

`/api/assistants/*`: the connected apps (OAuth sign-ins), personal access
keys and recent calls of the member making the request, and nothing of
anyone else's: an id that isn't theirs is a 404, like one that doesn't
exist. Creating a key needs `agent.mcp.use`; listing and revoking never
do, so a member who lost the feature can still disconnect everything.
"""

from datetime import datetime
from urllib.parse import urlsplit
from typing import List, Optional

from django.utils import timezone
from ninja import Router, Schema
from pydantic import Field

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import feature_denied_body

from . import member_keys, oauth
from .models import (
    AgentGrant,
    AgentMemberKey,
    AgentPilotCall,
    AgentPilotSettings,
)

router = Router(tags=["AI assistants"], auth=AuthBearer())

RECENT_CALLS_MAX = 50


class ConnectedAppSchema(Schema):
    id: int
    name: str
    host: str
    created_at: datetime
    expires_at: datetime
    last_used_at: Optional[datetime] = None
    is_admin: bool


class MemberKeySchema(Schema):
    id: int
    name: str
    key_prefix: str
    created_at: datetime
    expires_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None


class AssistantsSchema(Schema):
    mcp_url: str
    enabled: bool
    can_use: bool
    max_keys: int
    expiry_days: List[int]
    apps: List[ConnectedAppSchema]
    keys: List[MemberKeySchema]


class NewKeyRequest(Schema):
    name: str = Field(min_length=1, max_length=member_keys.MAX_NAME_LENGTH)
    expires_in_days: Optional[int] = None


class NewKeySchema(MemberKeySchema):
    # Shown once: only its hash is stored.
    key: str


class RecentCallSchema(Schema):
    id: int
    tool: str
    ok: bool
    refused: bool
    error: str
    via: str
    duration_ms: int
    created_at: datetime


def _host(uri_list) -> str:
    for uri in uri_list:
        host = urlsplit(uri).netloc
        if host:
            return host
    return ""


def _active_grants(user):
    return (
        AgentGrant.objects.filter(
            user=user, revoked_at=None, expires_at__gt=timezone.now()
        )
        .select_related("client")
        .order_by("-created_at")
    )


@router.get(
    "",
    summary="My connected AI apps and access keys",
    response={200: AssistantsSchema},
)
def get_assistants(request):
    user = request.auth
    return {
        "mcp_url": oauth.resource(),
        "enabled": AgentPilotSettings.get().enabled,
        "can_use": oauth.may_sign_in(user),
        "max_keys": member_keys.MAX_ACTIVE_KEYS,
        "expiry_days": list(member_keys.EXPIRY_DAYS_CHOICES),
        "apps": [
            {
                "id": g.pk,
                "name": oauth.client_app_name(g.client),
                "host": _host(g.client.redirect_uris),
                "created_at": g.created_at,
                "expires_at": g.expires_at,
                "last_used_at": g.last_used_at,
                "is_admin": g.is_admin,
            }
            for g in _active_grants(user)
        ],
        "keys": list(member_keys.active_keys(user).order_by("-created_at")),
    }


@router.post(
    "/keys",
    summary="Create a personal access key (shown once)",
    response={201: NewKeySchema, 400: ErrorResponse, 403: ErrorResponse},
)
def post_key(request, payload: NewKeyRequest):
    user = request.auth
    if not oauth.may_sign_in(user):
        return 403, feature_denied_body(user, oauth.USE_FEATURE)
    try:
        key, raw = member_keys.create_key(
            user, payload.name, payload.expires_in_days
        )
    except member_keys.MemberKeyError as e:
        return 400, ErrorResponse(detail=str(e))
    return 201, {
        "id": key.pk,
        "name": key.name,
        "key_prefix": key.key_prefix,
        "created_at": key.created_at,
        "expires_at": key.expires_at,
        "last_used_at": None,
        "key": raw,
    }


@router.delete(
    "/keys/{int:key_id}",
    summary="Revoke one of my access keys",
    response={200: ErrorResponse, 404: ErrorResponse},
)
def delete_key(request, key_id: int):
    key = AgentMemberKey.objects.filter(pk=key_id, user=request.auth).first()
    if key is None:
        return 404, ErrorResponse(detail="Unknown key")
    member_keys.revoke_key(key, "revoked by its owner")
    return 200, ErrorResponse(detail="revoked")


@router.delete(
    "/apps/{int:grant_id}",
    summary="Disconnect one of my AI apps",
    response={200: ErrorResponse, 404: ErrorResponse},
)
def delete_app(request, grant_id: int):
    grant = (
        AgentGrant.objects.filter(pk=grant_id, user=request.auth)
        .select_related("user")
        .first()
    )
    if grant is None:
        return 404, ErrorResponse(detail="Unknown app")
    oauth.revoke_grant(grant, "disconnected by its owner")
    return 200, ErrorResponse(detail="disconnected")


@router.get(
    "/calls",
    summary="My assistants' recent calls",
    response={200: List[RecentCallSchema]},
)
def get_calls(request, limit: int = 25):
    limit = max(1, min(limit, RECENT_CALLS_MAX))
    rows = (
        AgentPilotCall.objects.filter(user=request.auth)
        .select_related("grant__client", "member_key")
        .order_by("-created_at", "-id")[:limit]
    )
    # Never the arguments (they can hold pasted inventory) nor addresses.
    return [
        {
            "id": c.pk,
            "tool": c.tool,
            "ok": c.ok,
            "refused": c.refused,
            "error": c.error,
            "via": (
                f"Key: {c.member_key.name}"
                if c.member_key
                else oauth.client_app_name(c.grant.client) if c.grant else ""
            ),
            "duration_ms": c.duration_ms,
            "created_at": c.created_at,
        }
        for c in rows
    ]

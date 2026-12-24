"""Schemas and helpers shared by the /api/assistants routes."""

from datetime import datetime
from typing import List, Optional
from urllib.parse import urlsplit

from django.utils import timezone
from ninja import Schema

from agent_access.models import AgentGrant

RECENT_CALLS_MAX = 50


class ConnectedAppSchema(Schema):
    id: int
    name: str
    host: str
    created_at: datetime
    expires_at: datetime
    last_used_at: Optional[datetime] = None
    is_admin: bool


class AssistantsSchema(Schema):
    mcp_url: str
    enabled: bool
    can_use: bool
    apps: List[ConnectedAppSchema]


class AssistantAskSchema(Schema):
    available: bool
    connected: bool


class RecentCallSchema(Schema):
    id: int
    tool: str
    ok: bool
    refused: bool
    error: str
    via: str
    duration_ms: int
    created_at: datetime


def host_of(uri_list) -> str:
    for uri in uri_list:
        host = urlsplit(uri).netloc
        if host:
            return host
    return ""


def active_grants(user):
    return (
        AgentGrant.objects.filter(
            user=user, revoked_at=None, expires_at__gt=timezone.now()
        )
        .select_related("client")
        .order_by("-created_at")
    )

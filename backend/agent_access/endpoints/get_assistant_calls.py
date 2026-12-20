"""GET /api/assistants/calls - my assistants' recent calls."""

from typing import List

from agent_access import oauth
from agent_access.endpoints.schemas import RECENT_CALLS_MAX, RecentCallSchema
from agent_access.models import AgentPilotCall
from authentication import AuthBearer

PATH = "/calls"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "My assistants' recent calls",
    "response": {200: List[RecentCallSchema]},
}


def get_assistant_calls(request, limit: int = 25):
    limit = max(1, min(limit, RECENT_CALLS_MAX))
    rows = (
        AgentPilotCall.objects.filter(user=request.auth)
        .select_related("grant__client")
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
            "via": oauth.client_app_name(c.grant.client) if c.grant else "",
            "duration_ms": c.duration_ms,
            "created_at": c.created_at,
        }
        for c in rows
    ]

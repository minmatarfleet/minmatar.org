"""GET /api/assistants - my connected AI apps."""

from agent_access import oauth
from agent_access.endpoints.schemas import (
    AssistantsSchema,
    active_grants,
    host_of,
)
from agent_access.models import AgentPilotSettings
from authentication import AuthBearer

PATH = ""
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "My connected AI apps",
    "response": {200: AssistantsSchema},
}


def get_assistants(request):
    user = request.auth
    return {
        "mcp_url": oauth.resource(),
        "enabled": AgentPilotSettings.get().enabled,
        "can_use": oauth.may_sign_in(user),
        "apps": [
            {
                "id": g.pk,
                "name": oauth.client_app_name(g.client),
                "host": host_of(g.client.redirect_uris),
                "created_at": g.created_at,
                "expires_at": g.expires_at,
                "last_used_at": g.last_used_at,
                "is_admin": g.is_admin,
            }
            for g in active_grants(user)
        ],
    }

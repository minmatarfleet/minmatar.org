"""GET /api/assistants/ask/{tool} - may my assistant do this, and is Claude
connected? For the "Ask Claude" line on Admin's screens (#3844)."""

from agent_access import oauth, pilot
from agent_access.endpoints.schemas import (
    AssistantAskSchema,
    active_grants,
)
from agent_access.models import (
    SCOPE_PILOT,
    AgentGrant,
    AgentPilotSettings,
)
from authentication import AuthBearer

PATH = "/ask/{str:tool}"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "Whether my assistant may use a tool, and Claude is connected",
    "response": {200: AssistantAskSchema},
}


def get_assistant_ask(request, tool: str):
    user = request.auth
    # The same decision a call gets, for a sign-in this pilot could make:
    # the area's switches and the pilot's own rights, without admin scope.
    available = (
        AgentPilotSettings.get().enabled
        and oauth.may_sign_in(user)
        and pilot.authorize(
            pilot.Principal(AgentGrant(user=user, scope=SCOPE_PILOT)),
            pilot.ALL_TOOLS.get(tool),
        )
    )
    return {
        "available": available,
        "connected": available
        # Claude on the web, desktop and phone. Claude Code signs in on the
        # pilot's own machine, and a link to a new chat doesn't reach it.
        and any(
            oauth.uses_shared_callback(grant.client)
            for grant in active_grants(user)
        ),
    }

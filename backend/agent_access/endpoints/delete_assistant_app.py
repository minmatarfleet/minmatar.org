"""DELETE /api/assistants/apps/{grant_id} - disconnect one of my AI apps."""

from agent_access import oauth
from agent_access.models import AgentGrant
from app.errors import ErrorResponse
from authentication import AuthBearer

PATH = "/apps/{int:grant_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "Disconnect one of my AI apps",
    "response": {200: ErrorResponse, 404: ErrorResponse},
}


def delete_assistant_app(request, grant_id: int):
    grant = (
        AgentGrant.objects.filter(pk=grant_id, user=request.auth)
        .select_related("user")
        .first()
    )
    if grant is None:
        return 404, ErrorResponse(detail="Unknown app")
    oauth.revoke_grant(grant, "disconnected by its owner")
    return 200, ErrorResponse(detail="disconnected")

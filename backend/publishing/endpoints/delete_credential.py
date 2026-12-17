"""DELETE "/credentials/{platform}" - unlink YouTube, Instagram or TikTok."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import SetupTestOut
from publishing.models import Platform, PublishingCredential

PATH = "/credentials/{platform}"
METHOD = "delete"
ROUTE_SPEC = {
    "response": {200: SetupTestOut, 403: ErrorResponse, 404: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "Unlink the alliance's YouTube, Instagram or TikTok upload sign-in",
}


def delete_credential(request, platform: str):
    denied = denied_approve(request.user)
    if denied:
        return denied
    if platform not in Platform.values:
        return 404, ErrorResponse(detail="Unknown platform.")
    deleted, _ = PublishingCredential.objects.filter(
        platform=platform
    ).delete()
    if not deleted:
        return 404, ErrorResponse(detail="Not linked.")
    return 200, {"step": platform, "ok": True, "detail": "Unlinked."}

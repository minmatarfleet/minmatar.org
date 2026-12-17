"""GET "/connect/{platform}" - start linking YouTube or Instagram. The
browser opens it with ?token= (the pilot's JWT), like the creators connect."""

from typing import Optional

from django.shortcuts import redirect

from app.errors import ErrorResponse
from authentication import AuthOptional
from creators.router import _connect_user  # pylint: disable=protected-access
from groups.helpers.feature_access import can_use_feature
from publishing import oauth_flow

PATH = "/connect/{platform}"
METHOD = "get"
ROUTE_SPEC = {
    "response": {400: ErrorResponse, 401: ErrorResponse, 403: ErrorResponse},
    "auth": AuthOptional(),
    "summary": "Start signing in to YouTube or Instagram for publishing",
}


def get_connect(request, platform: str, token: Optional[str] = None):
    user = _connect_user(request, token)
    if user is None:
        return 401, ErrorResponse(detail="Unauthorized")
    if not can_use_feature(user, oauth_flow.APPROVE):
        return 403, ErrorResponse(detail="feature_denied")
    try:
        return redirect(oauth_flow.begin(request, platform, user))
    except ValueError as e:
        return 400, ErrorResponse(detail=str(e))

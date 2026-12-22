"""GET "/connect/{platform}" - start linking YouTube, Instagram or TikTok. The
browser opens it with ?code= (a one-time connect code, users/connect_codes.py),
like the creators connect."""

from typing import Optional

from django.shortcuts import redirect

from app.errors import ErrorResponse
from authentication import AuthOptional
from creators.router import _connect_user  # pylint: disable=protected-access
from groups.helpers.feature_access import require_feature
from publishing import oauth_flow

PATH = "/connect/{platform}"
METHOD = "get"
ROUTE_SPEC = {
    "response": {400: ErrorResponse, 401: ErrorResponse, 403: ErrorResponse},
    "auth": AuthOptional(),
    "summary": "Start signing in to YouTube, Instagram or TikTok for publishing",
}


def get_connect(request, platform: str, code: Optional[str] = None):
    user = _connect_user(request, code)
    if user is None:
        return 401, ErrorResponse(detail="Unauthorized")
    denied = require_feature(user, oauth_flow.SETUP)
    if denied:
        return denied
    try:
        return redirect(oauth_flow.begin(request, platform, user))
    except ValueError as e:
        return 400, ErrorResponse(detail=str(e))

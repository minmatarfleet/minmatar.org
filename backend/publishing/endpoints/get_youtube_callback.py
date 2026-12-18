"""GET "/youtube/callback" - where the platform sends the browser back."""

from typing import Optional

from publishing import oauth_flow
from publishing.models import Platform

PATH = "/youtube/callback"
METHOD = "get"
ROUTE_SPEC = {"include_in_schema": False, "auth": None}


def get_youtube_callback(
    request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    return oauth_flow.finish(request, Platform.YOUTUBE, code, state, error)

"""GET "/tiktok/callback" - where TikTok sends the browser back."""

from typing import Optional

from publishing import oauth_flow
from publishing.models import Platform

PATH = "/tiktok/callback"
METHOD = "get"
ROUTE_SPEC = {"include_in_schema": False, "auth": None}


def get_tiktok_callback(
    request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    return oauth_flow.finish(request, Platform.TIKTOK, code, state, error)

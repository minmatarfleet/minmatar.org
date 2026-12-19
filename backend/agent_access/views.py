"""The MCP endpoints agents (Claude) use to reach Discord, ESI and Reddit.

`POST /api/agent/mcp` is the pilot endpoint: a signed-in pilot's token,
tools by the pilot's rights (`pilot.py`, `oauth.py`). The rest of this
docstring is about the service-key endpoints.

`POST /api/agent/discord/mcp`, `POST /api/agent/esi/mcp` and
`POST /api/agent/reddit/mcp`, with
`Authorization: Bearer <agent key>`. A missing or bad key gets a 404, so the
endpoints aren't discoverable; so does a key without ESI access on the ESI
endpoint. Browser requests (any `Origin` header) are refused.
"""

import json

from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from . import keys, mcp, member_keys, oauth, pilot
from .esi_tools import ESI
from .media_tools import MEDIA
from .models import (
    AgentDiscordSettings,
    AgentEsiSettings,
    AgentPilotSettings,
    AgentMediaSettings,
    AgentRedditSettings,
)
from .reddit_tools import REDDIT

MAX_BODY_BYTES = 64 * 1024


def _not_found() -> HttpResponse:
    return HttpResponse(status=404)


def _no_constant(name):
    """NaN and Infinity aren't JSON: refuse them (they can't be stored in
    the audit log and no tool wants them)."""
    raise ValueError(f"Invalid JSON constant {name}")


def _read_body(request):
    """The JSON-RPC payload, or an HttpResponse refusing the request."""
    if request.method != "POST":
        # No server-sent event stream and no sessions to delete.
        response = HttpResponse(status=405)
        response["Allow"] = "POST"
        return None, response
    if len(request.body) > MAX_BODY_BYTES:
        return None, HttpResponse(status=413)
    try:
        return (
            json.loads(request.body or b"", parse_constant=_no_constant),
            None,
        )
    except (ValueError, UnicodeDecodeError):
        return None, JsonResponse(
            mcp.error_reply(None, mcp.PARSE_ERROR, "Invalid JSON"), status=400
        )


def _reply(payload, handle):
    if isinstance(payload, list):
        replies = [r for r in (handle(m) for m in payload) if r]
        if not replies:
            return HttpResponse(status=202)
        return JsonResponse(replies, safe=False)
    reply = handle(payload)
    if reply is None:
        return HttpResponse(status=202)
    return JsonResponse(reply)


def _serve(request, server: mcp.Server, enabled, allowed=None):
    if request.headers.get("Origin"):
        return HttpResponse(status=403)
    key = keys.authenticate(request)
    if key is None or (allowed is not None and not allowed(key)):
        return _not_found()
    if not enabled():
        return JsonResponse(
            {"detail": "Agent access is switched off"}, status=403
        )
    payload, refused = _read_body(request)
    if refused is not None:
        return refused
    meta = {
        "ip": keys.client_ip(request),
        "user_agent": request.headers.get("User-Agent", ""),
    }
    return _reply(payload, lambda m: mcp.handle(m, key, meta, server))


@csrf_exempt
def mcp_endpoint(request):
    return _serve(
        request, mcp.DISCORD, lambda: AgentDiscordSettings.get().enabled
    )


@csrf_exempt
def esi_mcp_endpoint(request):
    return _serve(
        request,
        ESI,
        lambda: AgentEsiSettings.get().enabled,
        allowed=lambda key: key.can_use_esi,
    )


@csrf_exempt
def media_mcp_endpoint(request):
    return _serve(
        request,
        MEDIA,
        lambda: AgentMediaSettings.get().enabled,
        allowed=lambda key: key.can_review_media,
    )


@csrf_exempt
def reddit_mcp_endpoint(request):
    return _serve(request, REDDIT, lambda: AgentRedditSettings.get().enabled)


def _unauthorized(reason: str) -> HttpResponse:
    """401 with where to sign in (RFC 9728): how Claude finds the login."""
    response = HttpResponse(status=401)
    challenge = (
        f'Bearer resource_metadata="{oauth.resource_metadata_url()}", '
        f'scope="{oauth.SCOPE_PILOT}"'
    )
    if reason:
        challenge += ', error="invalid_token"'
    response["WWW-Authenticate"] = challenge
    return response


@csrf_exempt
def pilot_mcp_endpoint(request):
    """A signed-in pilot's MCP: tools by their rights (pilot.py)."""
    if not AgentPilotSettings.get().enabled:
        return JsonResponse(
            {"detail": "Pilot sign-in is switched off"}, status=503
        )
    if keys.bearer_token(request).startswith(member_keys.PREFIX):
        member_key, reason = member_keys.authenticate(request)
        if member_key is None:
            return _unauthorized(reason)
        principal = pilot.Principal(member_key=member_key)
    else:
        grant, reason = oauth.authenticate(request)
        if grant is None:
            # Before the Origin check: the 401 is how a client finds sign-in.
            return _unauthorized(reason)
        principal = pilot.Principal(grant)
    if request.headers.get("Origin"):
        return HttpResponse(status=403)
    payload, refused = _read_body(request)
    if refused is not None:
        return refused
    meta = {
        "ip": keys.client_ip(request),
        "user_agent": request.headers.get("User-Agent", ""),
    }
    return _reply(payload, lambda m: pilot.handle(m, principal, meta))

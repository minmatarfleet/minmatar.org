"""HTTP endpoints of the pilot sign-in (see `oauth.py`).

- `GET /.well-known/oauth-protected-resource[/api/agent/mcp]` (RFC 9728)
- `GET /.well-known/oauth-authorization-server` (RFC 8414)
- `POST /api/agent/oauth/register` (RFC 7591)
- `GET|POST /api/agent/oauth/authorize`: the Discord login hop and the
  consent page
- `POST /api/agent/oauth/token`, `POST /api/agent/oauth/revoke`
"""

from __future__ import annotations

import json
from urllib.parse import urlencode

from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_deny
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_GET, require_http_methods

from . import keys, oauth
from .models import AgentPilotSettings

MAX_BODY_BYTES = 16 * 1024
AUTHORIZE_FIELDS = (
    "response_type",
    "client_id",
    "redirect_uri",
    "state",
    "scope",
    "code_challenge",
    "code_challenge_method",
    "resource",
)


def _json(body: dict, status: int = 200) -> JsonResponse:
    response = JsonResponse(body, status=status)
    response["Cache-Control"] = "no-store"
    response["Pragma"] = "no-cache"
    return response


def _oauth_error(error: oauth.OAuthError) -> JsonResponse:
    return _json(error.body(), status=error.status)


@require_GET
def protected_resource_metadata(request):
    return JsonResponse(oauth.protected_resource_metadata())


@require_GET
def authorization_server_metadata(request):
    return JsonResponse(oauth.authorization_server_metadata())


def _enabled() -> bool:
    return AgentPilotSettings.get().enabled


@csrf_exempt
@require_http_methods(["POST"])
def register(request):
    if not _enabled():
        return _json({"error": "temporarily_unavailable"}, status=503)
    ip = keys.client_ip(request)
    if oauth.ip_limited("register", ip, oauth.REGISTER_PER_HOUR, 3600):
        return _json({"error": "slow_down"}, status=429)
    if len(request.body) > MAX_BODY_BYTES:
        return HttpResponse(status=413)
    try:
        payload = json.loads(request.body or b"")
    except (ValueError, UnicodeDecodeError):
        return _json({"error": "invalid_client_metadata"}, status=400)
    try:
        client = oauth.register_client(payload, ip)
    except oauth.OAuthError as e:
        return _oauth_error(e)
    return _json(oauth.client_registration_response(client), status=201)


def _error_page(request, message: str, status: int = 400):
    response = render(
        request,
        "agent_access/sign_in_error.html",
        {"message": message},
        status=status,
    )
    response["Content-Security-Policy"] = "frame-ancestors 'none'"
    return response


def _redirect_error(req: oauth.AuthorizeRequest, error: oauth.OAuthError):
    query = {"error": error.error, "iss": oauth.issuer()}
    if error.description:
        query["error_description"] = error.description
    if req.state:
        query["state"] = req.state
    return redirect(f"{req.redirect_uri}?{urlencode(query)}")


def _login_redirect(request, fields: dict):
    # Back to the consent page (a GET, even when the Allow click POSTed).
    # Relative, so discord.views.safe_next_url keeps it (same host).
    next_url = f"{request.path}?{urlencode(fields)}"
    return redirect(f"/oauth2/login/?{urlencode({'next': next_url})}")


def _fields(data) -> dict:
    return {f: data.get(f) for f in AUTHORIZE_FIELDS if data.get(f)}


def _sign_in_refusal(request, req: oauth.AuthorizeRequest, fields: dict):
    """Why this pilot can't see the consent page yet, as a response."""
    user = request.user
    if not user.is_authenticated:
        return _login_redirect(request, fields)
    if req.wants_admin and not oauth.fresh_login(request):
        # Admin tools need this session to have logged in with Discord in
        # the last few minutes. No logout here: a cross-site GET mustn't be
        # able to sign anyone out; the login replaces the session anyway.
        return _login_redirect(request, fields)
    if not oauth.may_sign_in(user):
        reason = "Your account can't use the agent MCP"
    elif req.wants_admin and oauth.admin_client_too_old(req.client):
        reason = "Admin tools need a connector added just now: add it again"
    else:
        return None
    return _redirect_error(req, oauth.OAuthError("access_denied", reason))


@never_cache
@xframe_options_deny
@csrf_protect
@require_http_methods(["GET", "POST"])
def authorize(request):
    if not _enabled():
        return _error_page(request, "Sign-in is switched off.", status=503)
    ip = keys.client_ip(request)
    if oauth.ip_limited("authorize", ip, oauth.AUTHORIZE_PER_MINUTE, 60):
        return _error_page(request, "Too many attempts.", status=429)

    data = request.POST if request.method == "POST" else request.GET
    fields = _fields(data)
    if request.method == "POST":
        # Admin tools come only from the consent page's own box on this
        # POST, never from a scope carried in the link or a hidden field.
        fields["scope"] = (
            f"{oauth.SCOPE_PILOT} {oauth.SCOPE_ADMIN}"
            if data.get("admin") == "1"
            else oauth.SCOPE_PILOT
        )
    req = oauth.AuthorizeRequest(fields)
    try:
        req.check_client()
    except oauth.OAuthError as e:
        # Never redirect to an unverified URI: show the error here.
        return _error_page(request, e.description or e.error)
    try:
        req.check_rest()
    except oauth.OAuthError as e:
        return _redirect_error(req, e)

    user = request.user
    if req.wants_admin and (
        not oauth.may_use_admin(user)
        or not oauth.may_ask_for_admin(req.client)
    ):
        # Clients may ask for admin for everyone: sign in with what the
        # pilot may have instead of refusing.
        req.drop_admin()
        fields["scope"] = oauth.SCOPE_PILOT
    refusal = _sign_in_refusal(request, req, fields)
    if refusal is not None:
        return refusal

    if request.method == "GET":
        # The box always starts unticked and the form posts pilot scope.
        fields = {**fields, "scope": oauth.SCOPE_PILOT}
        response = render(
            request,
            "agent_access/consent.html",
            {
                "pilot": user,
                "host": req.redirect_host,
                "client_name": oauth.client_app_name(req.client),
                "client_registered": req.client.created_at,
                "offer_admin": oauth.may_use_admin(user)
                and oauth.may_ask_for_admin(req.client)
                and not oauth.admin_client_too_old(req.client),
                "fields": fields,
            },
        )
        response["Content-Security-Policy"] = "frame-ancestors 'none'"
        return response

    if request.POST.get("decision") != "allow":
        return _redirect_error(
            req, oauth.OAuthError("access_denied", "The pilot said no")
        )
    code = oauth.issue_code(req, user, ip)
    query = {"code": code, "state": req.state, "iss": oauth.issuer()}
    return redirect(f"{req.redirect_uri}?{urlencode(query)}")


@csrf_exempt
@require_http_methods(["POST"])
def token(request):
    if not _enabled():
        return _json({"error": "temporarily_unavailable"}, status=503)
    ip = keys.client_ip(request)
    if oauth.ip_limited("token", ip, oauth.TOKEN_PER_MINUTE, 60):
        return _json({"error": "slow_down"}, status=429)
    client_id = (request.POST.get("client_id") or "")[:64]
    if oauth.ip_limited(
        "token-client", client_id, oauth.TOKEN_PER_CLIENT_PER_MINUTE, 60
    ):
        return _json({"error": "slow_down"}, status=429)
    grant_type = request.POST.get("grant_type")
    try:
        if grant_type == "authorization_code":
            return _json(oauth.exchange_code(request.POST, ip))
        if grant_type == "refresh_token":
            return _json(oauth.refresh(request.POST, ip))
        raise oauth.OAuthError("unsupported_grant_type")
    except oauth.OAuthError as e:
        return _oauth_error(e)


@csrf_exempt
@require_http_methods(["POST"])
def revoke(request):
    oauth.revoke_token(request.POST.get("token") or "")
    return _json({})

"""Pilot sign-in for the agent MCP: OAuth 2.1 as the MCP spec defines it.

A pilot adds `/api/agent/mcp` to Claude as a connector. Claude finds this
authorization server from the endpoint's 401 (RFC 9728), registers itself
(RFC 7591), and sends the pilot through the Discord login and a consent
page (`oauth_views.py`). The pilot's tokens then carry who they are and the
scopes they allowed; what they may do is looked up again on every call
(`pilot.py`).

Hardening, all of it tested in `tests/test_oauth.py`:

- Public clients only, authorization code with PKCE S256, no other flow.
- Redirect URIs: an admin-editable allowlist of exact https callbacks
  (`AgentPilotSettings.allowed_redirect_uris`: Claude's, ChatGPT's) plus
  loopback (Claude Code, Gemini CLI), matched exactly against what the
  client registered. Admin tools only for Claude's and loopback callbacks.
- Codes, access and refresh tokens are random, stored only as SHA-256
  hashes, and short-lived. A code works once; a reused code or refresh
  token revokes the grant it made.
- Every token is bound to one resource (RFC 8707), this endpoint.
- The admin scope needs the `agent.mcp.admin` feature, a Discord login from
  the last few minutes and its own kill switch. A Claude Code sign-in is
  pinned to the IP that signed in; a claude.ai one can't be (claude.ai's
  servers make the calls). It lasts 30 days, like any sign-in.
- Every new sign-in DMs the pilot; an admin sign-in also reaches Sentry.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from app.cache import cache_add, cache_get, cache_set
from groups.helpers.feature_access import can_use_feature

from . import keys
from .models import (
    SCOPE_ADMIN,
    SCOPE_PILOT,
    AgentAuthCode,
    AgentChange,
    AgentGrant,
    AgentKey,
    AgentOAuthClient,
    AgentPilotSettings,
    AgentToken,
    redirect_uri_problem,
)

logger = logging.getLogger(__name__)

USE_FEATURE = "agent.mcp.use"
ADMIN_FEATURE = "agent.mcp.admin"
SCOPES = (SCOPE_PILOT, SCOPE_ADMIN)
# What clients are told to ask for. MCP clients ask for every advertised
# scope, so admin isn't advertised: superusers choose it on the consent page.
ADVERTISED_SCOPES = (SCOPE_PILOT,)

CODE_TTL = timedelta(seconds=60)
ACCESS_TTL = timedelta(minutes=15)
GRANT_TTL = timedelta(days=30)
# Admin sign-ins last as long as any other: the owner chose this (2026-12-20)
# over a 24-hour limit. A leaked admin sign-in is serious at any age; it is
# revoked from Account › AI assistants, and refused from another address.
ADMIN_GRANT_TTL = GRANT_TTL
ADMIN_FRESH_LOGIN = timedelta(minutes=5)
ADMIN_CLIENT_MAX_AGE = timedelta(minutes=10)

ACCESS_PREFIX = "mfp_"
REFRESH_PREFIX = "mfr_"
CODE_PREFIX = "mfc_"

CLAUDE_REDIRECT_URIS = (
    "https://claude.ai/api/mcp/auth_callback",
    "https://claude.com/api/mcp/auth_callback",
)
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "[::1]")
MAX_REDIRECT_URIS = 5
MAX_REDIRECT_URI_LENGTH = 500
MAX_STATE_LENGTH = 500
VERIFIER_RE = re.compile(r"^[A-Za-z0-9\-._~]{43,128}$")
CLIENT_NAME_RE = re.compile(r"[^\w .\-()]")

REGISTER_PER_HOUR = 20
TOKEN_PER_MINUTE = 120  # per address: claude.ai's users share its addresses
TOKEN_PER_CLIENT_PER_MINUTE = 10
AUTHORIZE_PER_MINUTE = 30


class OAuthError(Exception):
    """An OAuth error answer: `error` is the RFC 6749 code."""

    def __init__(self, error: str, description: str = "", status: int = 400):
        super().__init__(description or error)
        self.error = error
        self.description = description
        self.status = status

    def body(self) -> dict:
        body = {"error": self.error}
        if self.description:
            body["error_description"] = self.description
        return body


# URLs -------------------------------------------------------------------


def base_url() -> str:
    return settings.AGENT_MCP_BASE_URL.rstrip("/")


def issuer() -> str:
    return base_url()


def resource() -> str:
    return f"{base_url()}/api/agent/mcp"


def resource_metadata_url() -> str:
    return f"{base_url()}/.well-known/oauth-protected-resource/api/agent/mcp"


def protected_resource_metadata() -> dict:
    return {
        "resource": resource(),
        "authorization_servers": [issuer()],
        "scopes_supported": list(ADVERTISED_SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_name": "Minmatar Fleet",
    }


def authorization_server_metadata() -> dict:
    base = base_url()
    return {
        "issuer": issuer(),
        "authorization_endpoint": f"{base}/api/agent/oauth/authorize",
        "token_endpoint": f"{base}/api/agent/oauth/token",
        "registration_endpoint": f"{base}/api/agent/oauth/register",
        "revocation_endpoint": f"{base}/api/agent/oauth/revoke",
        "response_types_supported": ["code"],
        "response_modes_supported": ["query"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": list(ADVERTISED_SCOPES),
        "authorization_response_iss_parameter_supported": True,
    }


# Small helpers ----------------------------------------------------------


def _hash(raw: str) -> str:
    return keys.hash_key(raw)


def _new_secret(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


def ip_limited(bucket: str, ip: str | None, limit: int, seconds: int) -> bool:
    """True when this address has used up `limit` calls in the window."""
    key = f"agent_oauth:{bucket}:{ip or 'unknown'}"
    cache_add(key, 0, seconds)
    try:
        count = cache.incr(key)
    except Exception:  # pylint: disable=broad-except
        # expected: cache down or key evicted; fall back to read-then-write
        count = (cache_get(key) or 0) + 1
        cache_set(key, count, seconds)
    return count > limit


def allowed_redirect_uri(uri) -> bool:
    """A callback on the admin's allowlist (exact match), or loopback over
    plain http (Claude Code, Gemini CLI) while that is switched on."""
    if not isinstance(uri, str) or len(uri) > MAX_REDIRECT_URI_LENGTH:
        return False
    pilot_settings = AgentPilotSettings.get()
    if uri in pilot_settings.redirect_uri_list:
        # Re-checked here too: a bad line saved around the admin form's
        # validation is never trusted.
        return not redirect_uri_problem(uri)
    return pilot_settings.allow_loopback_redirects and is_loopback_redirect(
        uri
    )


def uses_shared_callback(client: AgentOAuthClient) -> bool:
    """A client that signs in through claude.ai's callback. Its calls come
    from claude.ai's servers, whose addresses change from call to call, so
    an admin sign-in made there can't be pinned to one address."""
    return any(uri in CLAUDE_REDIRECT_URIS for uri in client.redirect_uris)


def may_ask_for_admin(client: AgentOAuthClient) -> bool:
    """Admin tools only for a client whose every callback is Claude's or on
    the pilot's own machine. Other apps' callbacks (ChatGPT's) are shared
    and can't be pinned to an address, so they get pilot tools only."""
    return bool(client.redirect_uris) and all(
        uri in CLAUDE_REDIRECT_URIS or is_loopback_redirect(uri)
        for uri in client.redirect_uris
    )


def client_app_name(client: AgentOAuthClient) -> str:
    """What to call the app: its registered name, else the callback's
    host, else a generic label. Never trusted as an identity."""
    if client.name:
        return client.name
    for uri in client.redirect_uris:
        host = urlsplit(uri).hostname
        if host:
            return host
    return "An AI assistant"


def is_loopback_redirect(uri) -> bool:
    """A callback on the pilot's own machine (RFC 8252 native app), such
    as Claude Code's. Its code can only reach the computer of whoever
    clicked Allow, so a forwarded consent link hands the sender nothing.
    claude.ai's callback is shared by every claude.ai account and can't
    make that promise."""
    if not isinstance(uri, str) or len(uri) > MAX_REDIRECT_URI_LENGTH:
        return False
    try:
        parts = urlsplit(uri)
        port = parts.port
    except ValueError:
        return False
    host = (parts.netloc.rsplit(":", 1)[0] if port else parts.netloc).lower()
    return (
        parts.scheme == "http"
        and host in LOOPBACK_HOSTS
        and "@" not in parts.netloc
        and not parts.query
        and not parts.fragment
    )


def parse_scope(raw) -> str:
    """The requested scopes, normalised; `pilot` is always included."""
    if raw is None or raw == "":
        return SCOPE_PILOT
    if not isinstance(raw, str):
        raise OAuthError("invalid_scope", "scope must be a string")
    asked = set(raw.split())
    unknown = asked - set(SCOPES)
    if unknown:
        raise OAuthError("invalid_scope", "Unknown scope")
    asked.add(SCOPE_PILOT)
    return " ".join(s for s in SCOPES if s in asked)


def pkce_matches(verifier: str, challenge: str) -> bool:
    if not isinstance(verifier, str) or not VERIFIER_RE.match(verifier):
        return False
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return hmac.compare_digest(computed, challenge or "")


# Who may sign in --------------------------------------------------------


def may_sign_in(user: User | None) -> bool:
    return bool(
        user is not None
        and user.is_authenticated
        and user.is_active
        and can_use_feature(user, USE_FEATURE)
    )


def is_admin_user(user: User | None) -> bool:
    """Admin tools are for superusers, checked here in code. Superusers pass
    every pilot feature (`can_use_feature`), so `agent.mcp.admin` doesn't
    narrow this today; what it guarantees is that wiring the feature to a
    group never gives a non-superuser admin tools. The admin kill switch
    (`AgentPilotSettings.admin_enabled`) is the off switch."""
    return bool(
        user is not None
        and user.is_active
        and user.is_superuser
        and can_use_feature(user, ADMIN_FEATURE)
    )


def may_use_admin(user: User | None) -> bool:
    return (
        may_sign_in(user)
        and is_admin_user(user)
        and AgentPilotSettings.get().admin_enabled
    )


SESSION_LOGIN_AT = "agent_access_login_at"


def note_login(
    sender, request, user, **kwargs
):  # pylint: disable=unused-argument
    """`user_logged_in` receiver: when this session logged in. The account's
    `last_login` won't do: it moves when the account logs in anywhere."""
    if request is not None and hasattr(request, "session"):
        request.session[SESSION_LOGIN_AT] = timezone.now().timestamp()


def fresh_login(request) -> bool:
    """Did this browser session log in within the last few minutes?"""
    at = request.session.get(SESSION_LOGIN_AT)
    if not isinstance(at, (int, float)):
        return False
    age = timezone.now().timestamp() - at
    return 0 <= age <= ADMIN_FRESH_LOGIN.total_seconds()


def admin_client_too_old(client: AgentOAuthClient) -> bool:
    """An admin sign-in must come from a client registered just now, by the
    connector the superuser is adding: an older client is someone else's
    connector, and its consent link may have been sent to them."""
    return timezone.now() - client.created_at > ADMIN_CLIENT_MAX_AGE


# Registration (RFC 7591) ------------------------------------------------


def register_client(payload, ip: str | None) -> AgentOAuthClient:
    if not isinstance(payload, dict):
        raise OAuthError("invalid_client_metadata", "Expected a JSON object")
    uris = payload.get("redirect_uris")
    if (
        not isinstance(uris, list)
        or not uris
        or len(uris) > MAX_REDIRECT_URIS
        or not all(allowed_redirect_uri(u) for u in uris)
    ):
        raise OAuthError(
            "invalid_redirect_uri",
            "Redirect URIs must be an allowed app callback or a loopback "
            "address",
        )
    method = payload.get("token_endpoint_auth_method", "none")
    if method != "none":
        raise OAuthError(
            "invalid_client_metadata", "Only public clients (none)"
        )
    grant_types = payload.get("grant_types", ["authorization_code"])
    if not isinstance(grant_types, list) or not set(grant_types) <= {
        "authorization_code",
        "refresh_token",
    }:
        raise OAuthError("invalid_client_metadata", "Unsupported grant type")
    response_types = payload.get("response_types", ["code"])
    if response_types != ["code"]:
        raise OAuthError(
            "invalid_client_metadata", "Unsupported response type"
        )
    name = payload.get("client_name") or ""
    name = CLIENT_NAME_RE.sub("", name if isinstance(name, str) else "")
    return AgentOAuthClient.objects.create(
        client_id=secrets.token_urlsafe(24),
        name=name[:100],
        redirect_uris=list(dict.fromkeys(uris)),
        created_ip=ip,
    )


def client_registration_response(client: AgentOAuthClient) -> dict:
    return {
        "client_id": client.client_id,
        "client_id_issued_at": int(client.created_at.timestamp()),
        "client_name": client.name,
        "redirect_uris": client.redirect_uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }


# Authorization request --------------------------------------------------


class AuthorizeRequest:
    """A checked authorization request.

    `check_client()` validates what decides where errors may be sent (the
    client and its redirect URI): until it passes, errors are shown on our
    own page, never redirected. `check_rest()` validates the rest; its
    errors go back to the client's redirect URI.
    """

    def __init__(self, params):
        self.params = params
        self.client: AgentOAuthClient | None = None
        self.redirect_uri = ""
        self.state = ""
        self.scope = SCOPE_PILOT
        self.code_challenge = ""

    def check_client(self) -> None:
        client_id = self.params.get("client_id") or ""
        self.client = AgentOAuthClient.objects.filter(
            client_id=client_id
        ).first()
        if self.client is None:
            raise OAuthError("invalid_client", "Unknown client")
        uri = self.params.get("redirect_uri") or ""
        if uri not in self.client.redirect_uris or not allowed_redirect_uri(
            uri
        ):
            raise OAuthError("invalid_request", "Unregistered redirect URI")
        self.redirect_uri = uri

    def check_rest(self) -> None:
        self.state = self.params.get("state") or ""
        if not self.state or len(self.state) > MAX_STATE_LENGTH:
            raise OAuthError("invalid_request", "state is required")
        if self.params.get("response_type") != "code":
            raise OAuthError("unsupported_response_type", "Only code")
        if self.params.get("code_challenge_method") != "S256":
            raise OAuthError("invalid_request", "PKCE S256 is required")
        challenge = self.params.get("code_challenge") or ""
        if not re.match(r"^[A-Za-z0-9\-_]{43}$", challenge):
            raise OAuthError("invalid_request", "Bad code_challenge")
        self.code_challenge = challenge
        if self.params.get("resource") != resource():
            raise OAuthError("invalid_target", "resource must be this MCP")
        self.scope = parse_scope(self.params.get("scope"))

    def drop_admin(self) -> None:
        self.scope = SCOPE_PILOT

    @property
    def wants_admin(self) -> bool:
        return SCOPE_ADMIN in self.scope.split()

    @property
    def redirect_host(self) -> str:
        return urlsplit(self.redirect_uri).netloc


def issue_code(req: AuthorizeRequest, user: User, ip: str | None) -> str:
    raw = _new_secret(CODE_PREFIX)
    AgentAuthCode.objects.create(
        code_hash=_hash(raw),
        client=req.client,
        user=user,
        redirect_uri=req.redirect_uri,
        code_challenge=req.code_challenge,
        scope=req.scope,
        resource=resource(),
        created_ip=ip,
        expires_at=timezone.now() + CODE_TTL,
    )
    return raw


# Tokens -----------------------------------------------------------------


def _token_response(grant: AgentGrant) -> dict:
    now = timezone.now()
    access = _new_secret(ACCESS_PREFIX)
    refresh_raw = _new_secret(REFRESH_PREFIX)
    AgentToken.objects.bulk_create(
        [
            AgentToken(
                grant=grant,
                kind=AgentToken.ACCESS,
                token_hash=_hash(access),
                expires_at=min(now + ACCESS_TTL, grant.expires_at),
            ),
            AgentToken(
                grant=grant,
                kind=AgentToken.REFRESH,
                token_hash=_hash(refresh_raw),
                expires_at=grant.expires_at,
            ),
        ]
    )
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": int(
            (min(now + ACCESS_TTL, grant.expires_at) - now).total_seconds()
        ),
        "refresh_token": refresh_raw,
        "scope": grant.scope,
    }


def _require_client(params) -> AgentOAuthClient:
    client = AgentOAuthClient.objects.filter(
        client_id=params.get("client_id") or ""
    ).first()
    if client is None:
        raise OAuthError("invalid_client", "Unknown client", status=401)
    return client


def exchange_code(params, ip: str | None) -> dict:
    client = _require_client(params)
    raw = params.get("code") or ""
    code = (
        AgentAuthCode.objects.select_related("user", "grant")
        .filter(code_hash=_hash(raw), client=client)
        .first()
        if raw.startswith(CODE_PREFIX)
        else None
    )
    if code is None:
        raise OAuthError("invalid_grant", "Unknown code")
    now = timezone.now()
    if code.used_at is not None:
        if code.grant is not None:
            revoke_grant(code.grant, "authorization code reused")
        raise OAuthError("invalid_grant", "Code already used")
    if code.expires_at <= now:
        raise OAuthError("invalid_grant", "Code expired")
    if params.get("redirect_uri") != code.redirect_uri:
        raise OAuthError("invalid_grant", "redirect_uri does not match")
    if params.get("resource", code.resource) != code.resource:
        raise OAuthError("invalid_target", "resource does not match")
    if not pkce_matches(params.get("code_verifier"), code.code_challenge):
        raise OAuthError("invalid_grant", "PKCE verification failed")

    with transaction.atomic():
        spent = AgentAuthCode.objects.filter(pk=code.pk, used_at=None).update(
            used_at=now
        )
        if spent != 1:
            raise OAuthError("invalid_grant", "Code already used")

        user = code.user
        if not may_sign_in(user):
            raise OAuthError("access_denied", "You can't use the agent MCP")
        admin = SCOPE_ADMIN in code.scope.split()
        if admin and (
            not may_use_admin(user)
            or admin_client_too_old(client)
            or not may_ask_for_admin(client)
        ):
            raise OAuthError("access_denied", "Admin tools aren't available")

        grant = AgentGrant.objects.create(
            user=user,
            client=client,
            scope=code.scope,
            created_ip=ip,
            last_used_ip=ip,
            expires_at=now + (ADMIN_GRANT_TTL if admin else GRANT_TTL),
        )
        AgentAuthCode.objects.filter(pk=code.pk).update(grant=grant)
        if admin:
            _create_admin_key(grant)
        response = _token_response(grant)
    _announce(grant)
    return response


def refresh(params, ip: str | None) -> dict:
    client = _require_client(params)
    raw = params.get("refresh_token") or ""
    token = (
        AgentToken.objects.select_related("grant", "grant__user")
        .filter(token_hash=_hash(raw), kind=AgentToken.REFRESH)
        .first()
        if raw.startswith(REFRESH_PREFIX)
        else None
    )
    if token is None or token.grant.client_id != client.pk:
        raise OAuthError("invalid_grant", "Unknown refresh token")
    grant = token.grant
    if params.get("resource", resource()) != resource():
        raise OAuthError("invalid_target", "resource must be this MCP")
    if token.used_at is not None:
        revoke_grant(grant, "refresh token reused")
        raise OAuthError("invalid_grant", "Refresh token already used")
    now = timezone.now()
    if not grant.is_active or token.expires_at <= now:
        raise OAuthError("invalid_grant", "Sign-in ended; sign in again")
    reason = grant_problem(grant, ip)
    if reason:
        revoke_grant(grant, reason)
        raise OAuthError("invalid_grant", "Sign-in ended; sign in again")
    with transaction.atomic():
        spent = AgentToken.objects.filter(pk=token.pk, used_at=None).update(
            used_at=now
        )
        response = _token_response(grant) if spent == 1 else None
    if response is None:
        # Outside the transaction, which the error would roll back.
        revoke_grant(grant, "refresh token reused")
        raise OAuthError("invalid_grant", "Refresh token already used")
    AgentGrant.objects.filter(pk=grant.pk).update(
        last_used_at=now, last_used_ip=ip
    )
    return response


def revoke_token(raw: str) -> None:
    """RFC 7009: revoking either token ends the whole grant."""
    if not isinstance(raw, str) or not raw.startswith(
        (ACCESS_PREFIX, REFRESH_PREFIX)
    ):
        return
    token = (
        AgentToken.objects.select_related("grant")
        .filter(token_hash=_hash(raw))
        .first()
    )
    if token is not None:
        revoke_grant(token.grant, "revoked by the client")


# Grants -----------------------------------------------------------------


def grant_problem(grant: AgentGrant, ip: str | None) -> str:
    """Why this grant may no longer be used, or "" when it may.

    Checked on every call and every refresh: rights come from the pilot's
    account as it is now, never from what the token was issued with.
    """
    pilot_settings = AgentPilotSettings.get()
    if not pilot_settings.enabled:
        return ""  # switched off, not revoked: refused by the caller
    user = grant.user
    if not user.is_active:
        return "account inactive"
    if not can_use_feature(user, USE_FEATURE):
        return "no longer allowed to use the agent MCP"
    if grant.is_admin:
        if not pilot_settings.admin_enabled:
            return "admin sign-ins switched off"
        if not is_admin_user(user):
            return "no longer allowed admin tools"
        if ip != grant.created_ip and not uses_shared_callback(grant.client):
            return f"admin token used from another address ({ip})"
    return ""


def authenticate(request) -> tuple[AgentGrant | None, str]:
    """The active grant behind the request's access token.

    Returns `(grant, "")`, or `(None, reason)` where an empty reason means
    no token was sent at all.
    """
    raw = keys.bearer_token(request)
    if not raw:
        return None, ""
    if not raw.startswith(ACCESS_PREFIX):
        return None, "invalid token"
    now = timezone.now()
    token = (
        AgentToken.objects.select_related("grant", "grant__user")
        .filter(
            token_hash=_hash(raw), kind=AgentToken.ACCESS, expires_at__gt=now
        )
        .first()
    )
    if token is None or not token.grant.is_active:
        return None, "invalid token"
    if not AgentPilotSettings.get().enabled:
        return None, "switched off"
    grant = token.grant
    ip = keys.client_ip(request)
    reason = grant_problem(grant, ip)
    if reason:
        revoke_grant(grant, reason)
        return None, "invalid token"
    if (
        grant.last_used_at is None
        or (now - grant.last_used_at).total_seconds() > 60
        or grant.last_used_ip != ip
    ):
        AgentGrant.objects.filter(pk=grant.pk).update(
            last_used_at=now, last_used_ip=ip
        )
    return grant, ""


def revoke_grant(grant: AgentGrant, reason: str) -> None:
    now = timezone.now()
    changed = AgentGrant.objects.filter(pk=grant.pk, revoked_at=None).update(
        revoked_at=now, revoke_reason=reason[:200]
    )
    AgentKey.objects.filter(grant=grant, revoked_at=None).update(
        revoked_at=now
    )
    grant.revoked_at = grant.revoked_at or now
    if changed:
        log = logger.error if grant.is_admin else logger.warning
        log(
            "Agent sign-in %s of %s revoked: %s",
            grant.pk,
            grant.user.username,
            reason,
        )


def revoke_all_for_user(user: User, reason: str) -> int:
    grants = list(AgentGrant.objects.filter(user=user, revoked_at=None))
    for grant in grants:
        revoke_grant(grant, reason)
    return len(grants)


def revoke_admin_grants(reason: str) -> int:
    grants = list(
        AgentGrant.objects.filter(revoked_at=None).filter(
            scope__contains=SCOPE_ADMIN
        )
    )
    revoked = [grant for grant in grants if grant.is_admin]
    for grant in revoked:
        revoke_grant(grant, reason)
    return len(revoked)


def _create_admin_key(grant: AgentGrant) -> AgentKey:
    """The key the admin tools run under for this sign-in.

    It has the production key's powers, so every Discord, ESI and Reddit
    rule, limit and audit table applies unchanged, counted per sign-in. Its
    secret is thrown away: it works only through this grant.
    """
    key = AgentKey(
        name=f"Sign-in: {grant.user.username} (#{grant.pk})",
        created_by=grant.user,
        can_write=True,
        can_use_esi=True,
        esi_all_characters=True,
        can_send_dms=True,
        expires_at=grant.expires_at,
        grant=grant,
    )
    keys.assign_new_key(key)
    key.save()
    return key


def _announce(grant: AgentGrant) -> None:
    """Tell the pilot about every new sign-in; admin ones reach Sentry."""
    # pylint: disable-next=import-outside-toplevel
    from notifications.service import notify_user

    when = timezone.localtime(grant.created_at).strftime("%Y-%m-%d %H:%M %Z")
    try:
        notify_user(
            grant.user,
            "agent.sign_in",
            {
                "client": client_app_name(grant.client),
                "ip": grant.created_ip or "unknown",
                "when": when,
                "admin": grant.is_admin,
            },
            idempotency_key=f"agent_sign_in:{grant.pk}",
        )
    except Exception:  # pylint: disable=broad-except
        # unexpected: the sign-in stands, but nobody was told; reach Sentry
        logger.exception("Agent sign-in %s: DM failed", grant.pk)
    if grant.is_admin:
        logger.error(
            "Admin agent sign-in by %s from %s (grant %s, until %s)",
            grant.user.username,
            grant.created_ip,
            grant.pk,
            grant.expires_at,
        )


def clean_up() -> dict:
    """Delete what can never be used again (daily task)."""
    now = timezone.now()
    codes, _ = AgentAuthCode.objects.filter(
        expires_at__lt=now - timedelta(days=1)
    ).delete()
    tokens, _ = AgentToken.objects.filter(expires_at__lt=now).delete()
    clients, _ = AgentOAuthClient.objects.filter(
        created_at__lt=now - timedelta(days=1), grants__isnull=True
    ).delete()
    previews, _ = AgentChange.objects.filter(
        status=AgentChange.Status.PREVIEW,
        expires_at__lt=now - timedelta(days=1),
    ).delete()
    return {
        "codes": codes,
        "tokens": tokens,
        "clients": clients,
        "previews": previews,
    }

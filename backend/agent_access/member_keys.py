"""Members' personal access keys for the pilot MCP.

For clients that send a header instead of signing in with OAuth. A key is
a pilot principal: the same pilot tools, per-pilot limits, refusal
counting and audit as an OAuth sign-in, limited to its member. It is never
an `AgentKey` and never reaches an admin tool (`pilot.admin_only` needs a
grant with the admin scope, which a key doesn't have).

Only the SHA-256 hash is stored; the raw key is returned once, at creation,
and is never logged.
"""

from __future__ import annotations

import logging
import secrets
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from . import keys, oauth
from .models import AgentMemberKey, AgentPilotSettings

logger = logging.getLogger(__name__)

PREFIX = "mfk_"
MAX_ACTIVE_KEYS = 5
MAX_NAME_LENGTH = 60
EXPIRY_DAYS_CHOICES = (30, 90, 180, 365)
FAILED_PER_MINUTE = 20
LAST_USED_WRITE_SECONDS = 60


class MemberKeyError(Exception):
    """A key request the member can fix (shown to them)."""


def active_keys(user: User):
    now = timezone.now()
    return AgentMemberKey.objects.filter(user=user, revoked_at=None).exclude(
        expires_at__lte=now
    )


def create_key(
    user: User, name: str, expires_in_days: int | None
) -> tuple[AgentMemberKey, str]:
    """A new key for this member and its raw value (shown once)."""
    name = " ".join((name or "").split())
    if not name or len(name) > MAX_NAME_LENGTH:
        raise MemberKeyError(f"Name must be 1-{MAX_NAME_LENGTH} characters")
    if not oauth.may_sign_in(user):
        raise MemberKeyError("Your account can't use the agent MCP")
    if expires_in_days is not None and (
        expires_in_days not in EXPIRY_DAYS_CHOICES
    ):
        raise MemberKeyError("Unknown expiry")
    with transaction.atomic():
        # Lock the member so two requests can't both pass the limit.
        User.objects.select_for_update().get(pk=user.pk)
        if active_keys(user).count() >= MAX_ACTIVE_KEYS:
            raise MemberKeyError(
                f"You can have {MAX_ACTIVE_KEYS} active keys: revoke one first"
            )
        raw = PREFIX + secrets.token_urlsafe(32)
        key = AgentMemberKey.objects.create(
            user=user,
            name=name,
            key_prefix=raw[:8],
            key_hash=keys.hash_key(raw),
            expires_at=(
                timezone.now() + timedelta(days=expires_in_days)
                if expires_in_days
                else None
            ),
        )
    logger.info("Member key %s created for user %s", key.pk, user.pk)
    return key, raw


def revoke_key(key: AgentMemberKey, reason: str) -> None:
    changed = AgentMemberKey.objects.filter(pk=key.pk, revoked_at=None).update(
        revoked_at=timezone.now(), revoke_reason=reason[:200]
    )
    if changed:
        logger.info(
            "Member key %s of user %s revoked: %s",
            key.pk,
            key.user_id,
            reason,
        )


def revoke_all_for_user(user: User, reason: str) -> int:
    count = 0
    for key in AgentMemberKey.objects.filter(user=user, revoked_at=None):
        revoke_key(key, reason)
        count += 1
    return count


def authenticate(request) -> tuple[AgentMemberKey | None, str]:
    """The active key behind the request's bearer token.

    `(key, "")`, or `(None, reason)`. Rights come from the account as it is
    now: an inactive account, or one that lost `agent.mcp.use`, is refused
    (the key itself is kept).
    """
    raw = keys.bearer_token(request)
    ip = keys.client_ip(request)
    key = None
    if raw.startswith(PREFIX) and len(raw) <= 100:
        key = (
            AgentMemberKey.objects.select_related("user")
            .filter(key_hash=keys.hash_key(raw))
            .first()
        )
    if key is None or not key.is_active:
        # A wrong, revoked or expired key. Rate-limited per address; the
        # key is never written to a log.
        if oauth.ip_limited("member-key-fail", ip, FAILED_PER_MINUTE, 60):
            return None, "slow down"
        return None, "invalid token"
    if not AgentPilotSettings.get().enabled:
        return None, "switched off"
    if not oauth.may_sign_in(key.user):
        return None, "invalid token"
    _note_used(key, ip)
    return key, ""


def _note_used(key: AgentMemberKey, ip: str | None) -> None:
    now = timezone.now()
    if (
        key.last_used_at is not None
        and (now - key.last_used_at).total_seconds() < LAST_USED_WRITE_SECONDS
        and key.last_used_ip == ip
    ):
        return
    AgentMemberKey.objects.filter(pk=key.pk).update(
        last_used_at=now, last_used_ip=ip
    )
    key.last_used_at = now
    key.last_used_ip = ip

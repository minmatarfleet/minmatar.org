"""Connect tokens and certificate binding.

**Connect** mints a one-time token (stored hashed, 2 minute expiry, bound to
the identity) inside a ``mumble://`` link. The first login with it binds the
client's certificate hash; later logins use the certificate. An empty hash
(a client without a certificate) is never bound or matched.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from voice.models import (
    MAX_CERTIFICATES,
    VoiceAuditEvent,
    VoiceCertificate,
    VoiceConnectToken,
    VoiceIdentity,
)

# Long enough for Mumble to start and show its first-launch prompts; still single use.
TOKEN_TTL = timedelta(minutes=10)
SERVER_TITLE = "Minmatar Fleet"
CLIENT_VERSION = "1.2.0"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def mint_token(identity: VoiceIdentity) -> str:
    token = secrets.token_urlsafe(24)
    VoiceConnectToken.objects.create(
        identity=identity,
        token_hash=hash_token(token),
        expires_at=timezone.now() + TOKEN_TTL,
    )
    VoiceAuditEvent.record(
        VoiceAuditEvent.KIND_CONNECT_TOKEN, character_id=identity.character_id
    )
    return token


def mumble_url(identity: VoiceIdentity, token: str) -> str:
    name = quote(identity.character_name, safe="")
    secret = quote(token, safe="")
    host = settings.VOICE_HOST
    port = int(settings.VOICE_PORT)
    return (
        f"mumble://{name}:{secret}@{host}:{port}/"
        f"?title={quote(SERVER_TITLE)}&version={CLIENT_VERSION}"
    )


# Why a redeem failed (voice.join_events records it).
REDEEM_OK = "ok"
REDEEM_NO_TOKEN = "no_token"
REDEEM_UNKNOWN = "unknown_token"
REDEEM_SPENT = "spent_token"
REDEEM_EXPIRED = "expired_token"
REDEEM_CERT_TAKEN = "certificate_taken"


@dataclass(frozen=True)
class RedeemResult:
    """What spending a token did. Never holds the token."""

    reason: str
    identity: VoiceIdentity | None = None
    # Known whenever the token was found, also when it was refused.
    character_id: int | None = None
    has_certificate: bool = False
    new_certificate: bool = False

    @property
    def ok(self) -> bool:
        return self.reason == REDEEM_OK


def redeem(token: str, cert_hash: str = "") -> RedeemResult:
    """Spend a connect token; bind the certificate when there is one.

    Refused (``identity`` None) for an unknown, spent or expired token, or a
    certificate bound to someone else; ``reason`` says which. A certificate
    bound to another character on the same account (the pilot's old main)
    moves over.
    """
    if not token:
        return RedeemResult(REDEEM_NO_TOKEN, has_certificate=bool(cert_hash))
    now = timezone.now()
    with transaction.atomic():
        row = (
            VoiceConnectToken.objects.select_for_update()
            .filter(token_hash=hash_token(token))
            .select_related("identity")
            .first()
        )
        if row is None:
            return RedeemResult(
                REDEEM_UNKNOWN, has_certificate=bool(cert_hash)
            )
        known = {
            "character_id": row.identity.character_id,
            "has_certificate": bool(cert_hash),
        }
        if row.used_at is not None:
            return RedeemResult(REDEEM_SPENT, **known)
        if row.expires_at <= now:
            return RedeemResult(REDEEM_EXPIRED, **known)
        if cert_hash and not _release_certificate(row.identity, cert_hash):
            return RedeemResult(REDEEM_CERT_TAKEN, **known)
        row.used_at = now
        row.save(update_fields=["used_at"])
        new_certificate = False
        if cert_hash:
            new_certificate = not row.identity.certificates.filter(
                cert_hash=cert_hash
            ).exists()
            bind_certificate(row.identity, cert_hash)
        return RedeemResult(
            REDEEM_OK,
            identity=row.identity,
            new_certificate=new_certificate,
            **known,
        )


def _release_certificate(identity: VoiceIdentity, cert_hash: str) -> bool:
    """Free a certificate bound to another identity, so this one can bind it.

    Allowed only when both characters are on the same site account: the
    pilot changed their main and connects with the same Mumble client.
    Returns False when it belongs to someone else.
    """
    # pylint: disable=import-outside-toplevel
    from voice.access import owner_user_id
    from voice.publisher import unpublish_certificate

    others = list(
        VoiceCertificate.objects.filter(cert_hash=cert_hash)
        .exclude(identity=identity)
        .select_related("identity")
    )
    if not others:
        return True
    owner = owner_user_id(identity.character_id)
    if owner is None or any(
        owner_user_id(cert.identity.character_id) != owner for cert in others
    ):
        return False
    unpublish_certificate(cert_hash)
    for cert in others:
        VoiceAuditEvent.record(
            VoiceAuditEvent.KIND_CERT_REVOKED,
            character_id=cert.identity.character_id,
        )
        cert.delete()
    return True


def bind_certificate(
    identity: VoiceIdentity, cert_hash: str
) -> VoiceCertificate | None:
    """Bind a certificate, replacing the least recently used beyond three."""
    if not cert_hash:
        return None
    cert, created = VoiceCertificate.objects.get_or_create(
        identity=identity,
        cert_hash=cert_hash,
        defaults={"last_used_at": timezone.now()},
    )
    if not created:
        return cert
    VoiceAuditEvent.record(
        VoiceAuditEvent.KIND_CERT_BOUND, character_id=identity.character_id
    )
    extra = list(
        identity.certificates.order_by("-last_used_at", "-created_at")[
            MAX_CERTIFICATES:
        ]
    )
    if extra:
        # pylint: disable=import-outside-toplevel
        from voice.publisher import unpublish_certificate

        for old in extra:
            unpublish_certificate(old.cert_hash)
            old.delete()
    return cert


def identity_for_certificate(cert_hash: str) -> VoiceIdentity | None:
    if not cert_hash:
        return None
    cert = (
        VoiceCertificate.objects.filter(cert_hash=cert_hash)
        .select_related("identity")
        .first()
    )
    if cert is None:
        return None
    VoiceCertificate.objects.filter(pk=cert.pk).update(
        last_used_at=timezone.now()
    )
    return cert.identity

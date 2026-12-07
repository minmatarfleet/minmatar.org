"""The login decision Murmur asks for on every connect.

Pure logic, so it is tested without Ice; ``main.py`` wraps it in the Ice
``ServerAuthenticator`` servant.

Murmur's return codes: a user id (>= 0) accepts; -1 refuses ("Wrong
certificate or password"); -3 means "can not be verified currently, try
again later". -2 (fall through to Murmur's own user database) is never
returned: nobody is registered on the server.

A refusal can't say why. Murmur 1.5 sends the client a reject type, and
the client shows its own fixed text for it ("Wrong certificate or
password", with a password box), dropping any reason. Letting an unknown
client in to show it a message would send it the whole channel tree and
every connected name first, so unknown certificates stay refused and the
guidance lives on my.minmatar.org/voice, worded after Mumble's dialog. The
reason is logged so the refusals can be told apart.
"""

from __future__ import annotations

import concurrent.futures
import logging
from dataclasses import dataclass, field

from voice_auth.records import Unavailable

logger = logging.getLogger(__name__)

REFUSE = -1
UNAVAILABLE = -3
SUPERUSER = "SuperUser"

# Why a client without a usable record was refused.
LINK_USED = "link_used"  # a password that is no connect token (spent, expired, typed)
UNKNOWN_CERTIFICATE = "unknown_certificate"  # no record for the certificate
NO_CERTIFICATE = "no_certificate"  # neither a certificate nor a password


@dataclass
class Decision:
    result: int
    name: str = ""
    groups: list[str] = field(default_factory=list)
    reason: str = ""

    @property
    def accepted(self) -> bool:
        return self.result >= 0

    def as_ice(self):
        return self.result, self.name, list(self.groups)


def _accept(record) -> Decision:
    if not record.get("admitted") or record.get("banned"):
        return Decision(REFUSE, reason=record.get("reason") or "no_access")
    identity_id = record.get("identity_id")
    if identity_id is None:
        return Decision(REFUSE, reason="no_identity")
    return Decision(
        int(identity_id),
        name=record.get("display_name") or "",
        groups=list(record.get("server_groups") or []),
        reason="ok",
    )


def authenticate(name: str, password: str, cert_hash: str, store) -> Decision:
    """Bound certificate first, then a one-time connect token."""
    if (name or "").strip().lower() == SUPERUSER.lower():
        return Decision(REFUSE, reason="superuser")
    try:
        refused = None
        if cert_hash:
            record = store.by_certificate(cert_hash)
            if record is not None:
                # A bound certificate decides the identity; a spent token
                # sent alongside it is ignored.
                decision = _accept(record)
                if decision.accepted or not password:
                    return decision
                # Refused (e.g. no longer the account's main): a fresh token
                # may move the certificate to the new main. Django only
                # allows that within one account.
                refused = decision
        if password:
            record = store.redeem(password, cert_hash or "")
            if record is not None:
                return _accept(record)
        if refused is not None:
            return refused
    except Unavailable as exc:
        logger.warning("Voice access could not be checked: %s", exc)
        return Decision(UNAVAILABLE, reason="unavailable")
    if password:
        return Decision(REFUSE, reason=LINK_USED)
    if cert_hash:
        return Decision(REFUSE, reason=UNKNOWN_CERTIFICATE)
    return Decision(REFUSE, reason=NO_CERTIFICATE)


def authenticate_within(
    name: str,
    password: str,
    cert_hash: str,
    store,
    executor: concurrent.futures.Executor,
    deadline: float,
) -> Decision:
    """``authenticate``, but never slower than ``deadline`` seconds.

    Murmur calls the authenticator synchronously on its main thread, with
    no timeout: until we answer, it serves no voice and no Ice call. A slow
    Redis or Django becomes "try again later" (-3) instead, and so does any
    unexpected error: an exception would make Murmur drop the authenticator,
    and then nobody can log in until we reconnect.
    """
    future = executor.submit(authenticate, name, password, cert_hash, store)
    try:
        return future.result(timeout=deadline)
    except concurrent.futures.TimeoutError:
        logger.warning(
            "Voice access check took over %.1f s; asked the client to retry", deadline
        )
        return Decision(UNAVAILABLE, reason="slow")
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("Voice access check failed")
        return Decision(UNAVAILABLE, reason="error")

"""Encrypt the publishing tokens at rest (MultiFernet, so the key rotates).

`PUBLISHING_ENCRYPTION_KEYS` is a comma-separated list of Fernet keys, the
newest first: new values are encrypted with the first, and every key can
decrypt. Make one with:

    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

The keys are set in the environment of app, beat and the media worker, and
kept with the backup keys: without them the stored tokens are useless and
YouTube and Instagram have to be linked again.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings


class EncryptionNotConfigured(Exception):
    """No usable PUBLISHING_ENCRYPTION_KEYS."""


def _keys() -> list[str]:
    raw = getattr(settings, "PUBLISHING_ENCRYPTION_KEYS", "") or ""
    return [k.strip() for k in raw.split(",") if k.strip()]


def _fernet() -> MultiFernet:
    keys = _keys()
    if not keys:
        raise EncryptionNotConfigured("PUBLISHING_ENCRYPTION_KEYS is not set")
    try:
        return MultiFernet([Fernet(k.encode()) for k in keys])
    except (ValueError, TypeError) as e:
        raise EncryptionNotConfigured(
            "PUBLISHING_ENCRYPTION_KEYS holds a key that isn't a Fernet key"
        ) from e


def is_configured() -> bool:
    try:
        _fernet()
    except EncryptionNotConfigured:
        return False
    return True


def encrypt(value: str) -> str:
    if not value:
        return ""
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as e:
        raise EncryptionNotConfigured(
            "A stored token can't be decrypted with the current keys"
        ) from e


def self_test() -> str:
    """Round-trip a value; returns "" when it works, else the problem."""
    try:
        if decrypt(encrypt("publishing-check")) != "publishing-check":
            return "The round trip returned a different value"
    except EncryptionNotConfigured as e:
        return str(e)
    return ""

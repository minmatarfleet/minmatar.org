"""One-time codes that start a connect flow (YouTube, Twitch, Reddit, the
publishing platforms, the Discord bot installs) without a session token in
the URL.

The website's server mints a code for the signed-in pilot
(``POST /api/users/connect-codes``) with a random nonce it also puts in a
``connect_nonce`` cookie on the browser, then sends the browser to the
connect URL with ``?code=``. The API accepts the code once, within
``CODE_SECONDS``, and only from the browser holding that nonce. A link with
someone else's code therefore starts nothing: the nonce cookie is set by
our website only, the same way the Discord sign-in state is bound to the
browser (docs/auth/authentication.md, "Sign-in state").
"""

import hashlib
import hmac
import logging
import secrets

from django.contrib.auth.models import User
from django.core.cache import cache

logger = logging.getLogger(__name__)

CODE_SECONDS = 120
NONCE_COOKIE = "connect_nonce"
KEY_PREFIX = "connect-code:"


def _digest(nonce: str) -> str:
    return hashlib.sha256(nonce.encode()).hexdigest()


class CodeUnavailable(Exception):
    """The cache could not store a code: the connect can't start now."""


def issue(user: User, nonce: str) -> str:
    """A new code for user, bound to the browser holding nonce."""
    code = secrets.token_urlsafe(24)
    try:
        cache.set(
            KEY_PREFIX + code,
            {"user_id": user.pk, "nonce": _digest(nonce)},
            CODE_SECONDS,
        )
    except Exception as e:  # pylint: disable=broad-except
        logger.warning("connect code write failed", exc_info=True)
        raise CodeUnavailable() from e
    return code


def consume(request, code: str) -> User | None:
    """The active user the code was minted for, or None. A code works once,
    and only with the nonce cookie of the browser it was minted for."""
    if not code:
        return None
    key = KEY_PREFIX + code
    try:
        entry = cache.get(key)
        # Only the request whose delete removed the key may use it, so two
        # requests racing with one code can't both start a connect.
        claimed = entry is not None and cache.delete(key)
    except Exception:  # pylint: disable=broad-except
        # The cache is Redis: an outage fails the connect, nothing else.
        logger.warning("connect code lookup failed", exc_info=True)
        return None
    nonce = request.COOKIES.get(NONCE_COOKIE, "")
    if not claimed or not nonce:
        return None
    if not hmac.compare_digest(entry["nonce"], _digest(nonce)):
        return None
    return User.objects.filter(pk=entry["user_id"], is_active=True).first()

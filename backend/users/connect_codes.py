"""One-time codes that start a connect flow (YouTube, Twitch, Reddit, the
publishing platforms, the Discord bot installs) without a session token in
the URL.

The website's server mints a code for the signed-in pilot
(``POST /api/users/connect-codes``) with a random nonce it also puts in a
``connect_nonce`` cookie on the browser, then sends the browser to the
connect URL with ``?code=``. The API accepts the code once, within
``CODE_SECONDS``, and only from the browser holding that nonce. A link with
someone else's code therefore starts nothing.

The cookie is on the parent domain so the API host can read it. In
production its name has the ``__Secure-`` prefix, so browsers accept it
only when it is set over HTTPS with the Secure flag: a plain-HTTP page on
some other minmatar.org host can't plant one. Our own HTTPS hosts still
could, which is why no third-party content is served from a minmatar.org
subdomain.
"""

import hashlib
import hmac
import logging
import secrets

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache

logger = logging.getLogger(__name__)

CODE_SECONDS = 120


def nonce_cookie() -> str:
    """The nonce cookie's name: Secure-prefixed outside local development,
    matching frontend/app/src/helpers/connect_code.ts."""
    return "connect_nonce" if settings.DEBUG else "__Secure-connect_nonce"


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
    # Raw cache calls, not app/cache.py's helpers: cache_delete can't say
    # whether it removed the key, and that answer is what makes a code
    # single use.
    try:
        entry = cache.get(key)
        # Only the request whose delete removed the key may use it, so two
        # requests racing with one code can't both start a connect.
        claimed = entry is not None and cache.delete(key)
    except Exception:  # pylint: disable=broad-except
        # The cache is Redis: an outage fails the connect, nothing else.
        logger.warning("connect code lookup failed", exc_info=True)
        return None
    nonce = request.COOKIES.get(nonce_cookie(), "")
    if not claimed or not nonce:
        return None
    if not hmac.compare_digest(entry["nonce"], _digest(nonce)):
        return None
    return User.objects.filter(pk=entry["user_id"], is_active=True).first()

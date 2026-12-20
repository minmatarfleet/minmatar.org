"""The ``state`` of a Discord sign-in, bound to the browser that started it.

A sign-in starts by storing a random value in the session and sending it to
Discord; the callback accepts a ``code`` only when Discord hands the same
value back. A code someone else obtained is refused, because it arrives
without the value this browser's session holds.
"""

import hmac
import re
import secrets

SESSION_PREFIX = "oauth_state:"

# A caller's own state (the website's cookie value) that the callback hands
# back unchanged on the final redirect.
CLIENT_STATE_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")


def begin_state(request, flow: str) -> str:
    """A new random state for ``flow``, remembered in the session."""
    state = secrets.token_urlsafe(32)
    request.session[SESSION_PREFIX + flow] = state
    return state


def consume_state(request, flow: str, returned: str | None) -> bool:
    """True when ``returned`` is the state this session began for ``flow``.

    A state works once: it is removed whether or not it matched.
    """
    expected = request.session.pop(SESSION_PREFIX + flow, None)
    if not expected or not returned:
        return False
    return hmac.compare_digest(str(expected), str(returned))


def valid_client_state(value: str | None) -> str | None:
    """``value`` when it is a plain token a caller may ask to get back."""
    if value and CLIENT_STATE_RE.match(value):
        return value
    return None

"""Which web push subscriptions are accepted and sent to.

The server POSTs to a subscription's endpoint, so only https endpoints on a
browser vendor's push service are used.
"""

from __future__ import annotations

import json
from urllib.parse import urlsplit

MAX_SUBSCRIPTION_CHARS = 4_000
MAX_SUBSCRIPTIONS_PER_USER = 20

# Exact hosts, and domains whose subdomains are push services.
PUSH_HOSTS = frozenset({"fcm.googleapis.com", "android.googleapis.com"})
PUSH_DOMAINS = (
    "push.services.mozilla.com",
    "notify.windows.com",
    "push.apple.com",
)


def push_endpoint_allowed(endpoint) -> bool:
    if not isinstance(endpoint, str):
        return False
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme != "https" or not host:
        return False
    if parts.username or parts.password or port not in (None, 443):
        return False
    return host in PUSH_HOSTS or any(
        host == d or host.endswith("." + d) for d in PUSH_DOMAINS
    )


def parse_subscription(raw: str) -> dict | None:
    """The subscription as a dict when it is a push subscription we accept."""
    if not isinstance(raw, str) or len(raw) > MAX_SUBSCRIPTION_CHARS:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict) or not push_endpoint_allowed(
        data.get("endpoint")
    ):
        return None
    keys = data.get("keys")
    if not isinstance(keys, dict) or not all(
        isinstance(keys.get(k), str) and keys.get(k)
        for k in ("p256dh", "auth")
    ):
        return None
    return data

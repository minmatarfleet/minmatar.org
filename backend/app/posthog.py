"""Server-side PostHog events.

The website sends its own events from the browser (``Posthog.astro``). This
sends the few the server is the only one to see, such as a Mumble login
spending a connect token (``voice.join_events``). Call it from a Celery task,
never from a request: it waits on PostHog.

``POSTHOG_PROJECT_KEY`` is the same public, write-only project key the
website ships. It is empty with DEBUG on, so dev and tests never send.
Events carry ids only: no tokens, no IP addresses (``$ip`` is cleared, so
PostHog doesn't record the server's address either, and GeoIP is off).
"""

from __future__ import annotations

import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

CAPTURE_PATH = "/i/v0/e/"
TIMEOUT_SECONDS = 5


def enabled() -> bool:
    return bool(settings.POSTHOG_PROJECT_KEY)


def capture(
    event: str,
    distinct_id: str,
    properties: dict | None = None,
    *,
    person: bool = True,
) -> bool:
    """Send one event. Returns False when disabled or PostHog refused it.

    ``person=False`` records the event without creating a PostHog person
    (for ids that aren't a site account, like a guest's character).
    """
    if not enabled():
        return False
    props = {
        **(properties or {}),
        "$ip": None,
        "$geoip_disable": True,
        "$lib": "minmatar-backend",
    }
    if not person:
        props["$process_person_profile"] = False
    response = requests.post(
        settings.POSTHOG_HOST.rstrip("/") + CAPTURE_PATH,
        json={
            "api_key": settings.POSTHOG_PROJECT_KEY,
            "event": event,
            "distinct_id": distinct_id,
            "properties": props,
        },
        timeout=TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        logger.warning(
            "PostHog refused %s: HTTP %s", event, response.status_code
        )
        return False
    return True

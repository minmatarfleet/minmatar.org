"""Whether a pilot's YouTube link opens for someone without an account.

YouTube's oEmbed answers for a public or unlisted video and refuses a
private or missing one. It needs no key and has no quota we spend. The pilot
waits on the answer, so it is read once, with a short timeout. See
docs/architecture/external-limits.md.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import parse_qs, urlsplit

import requests

logger = logging.getLogger(__name__)

OEMBED_URL = "https://www.youtube.com/oembed"
TIMEOUT = (3, 5)
_VIDEO_ID = re.compile(r"[\w-]{11}", re.ASCII)
_HOSTS = {"youtube.com", "youtube-nocookie.com"}
_PATHS = {"live", "shorts", "embed", "v"}


class CannotOpen(Exception):
    """The video is private, deleted, or was never there."""


def video_id(link: str) -> str | None:
    """The id in any of YouTube's links, or None when it isn't one."""
    link = link.strip()
    try:
        parts = urlsplit(link if "://" in link else f"https://{link}")
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if parts.scheme not in ("http", "https"):
        return None
    for prefix in ("www.", "m.", "music."):
        host = host.removeprefix(prefix)
    path = [part for part in parts.path.split("/") if part]
    found = ""
    if host == "youtu.be" and path:
        found = path[0]
    elif host in _HOSTS and path:
        if path[0] == "watch":
            found = parse_qs(parts.query).get("v", [""])[0]
        elif path[0] in _PATHS and len(path) > 1:
            found = path[1]
    return found if _VIDEO_ID.fullmatch(found) else None


def read_title(found: str) -> str:
    """The video's title; "" when YouTube can't be asked, which doesn't
    stop a pilot sharing. Raises ``CannotOpen``."""
    try:
        response = requests.get(
            OEMBED_URL,
            params={
                "url": f"https://www.youtube.com/watch?v={found}",
                "format": "json",
            },
            timeout=TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException:
        logger.warning("YouTube didn't answer about video %s", found)
        return ""
    if response.status_code in (400, 401, 403, 404):
        raise CannotOpen(found)
    if response.status_code != 200:
        logger.warning(
            "YouTube answered %s about video %s", response.status_code, found
        )
        return ""
    try:
        title = response.json().get("title")
    except (ValueError, AttributeError):
        return ""
    return title if isinstance(title, str) else ""

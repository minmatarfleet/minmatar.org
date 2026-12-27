"""The size of a post's first picture, read from the start of the file."""

from __future__ import annotations

import logging
from urllib.parse import urlsplit

import requests
from celery.exceptions import SoftTimeLimitExceeded
from PIL import ImageFile

from app.safe_fetch import (
    UnresolvedHost,
    UnsafeAddress,
    pinned_to,
    public_address,
)

logger = logging.getLogger(__name__)

FETCH_TIMEOUT = (5, 10)
# The size is in the first kilobytes of a PNG, JPEG or WebP. A JPEG can put a
# color profile and a thumbnail before it.
READ_LIMIT = 512 * 1024
CHUNK = 16 * 1024


class TryLater(Exception):
    """The host didn't answer properly this time; the picture may be fine."""


def picture_size(url: str) -> tuple[int, int] | None:
    """Width and height of the picture at `url`, or None when there is no
    picture to read there. Raises TryLater when another try may work."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return None
    try:
        address = public_address(parts.hostname)
    except UnresolvedHost as exc:
        raise TryLater(f"{parts.hostname} doesn't resolve") from exc
    except UnsafeAddress:
        return None

    try:
        with pinned_to(parts.hostname, address):
            with requests.get(
                url,
                stream=True,
                timeout=FETCH_TIMEOUT,
                allow_redirects=False,
                headers={"User-Agent": "minmatar.org"},
            ) as reply:
                # A 403 can be a passing block on our server's address.
                if reply.status_code in (403, 429) or reply.status_code >= 500:
                    raise TryLater(f"{parts.hostname}: {reply.status_code}")
                if reply.status_code != 200:
                    return None
                return _read_size(reply)
    except requests.RequestException as exc:
        raise TryLater(f"{parts.hostname} didn't answer") from exc


def _read_size(reply) -> tuple[int, int] | None:
    parser = ImageFile.Parser()
    read = 0
    for chunk in reply.iter_content(chunk_size=CHUNK):
        try:
            parser.feed(chunk)
        except Exception as exc:  # pylint: disable=broad-except
            if isinstance(exc, SoftTimeLimitExceeded):
                raise
            # Pillow raises many kinds of error for a file it can't read.
            logger.info("Not a picture we can read", exc_info=True)
            return None
        if parser.image:
            width, height = parser.image.size
            return (width, height) if width and height else None
        read += len(chunk)
        if read >= READ_LIMIT:
            break
    return None

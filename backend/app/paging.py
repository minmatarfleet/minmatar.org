"""Bounds for the row offsets callers send (``?offset=``, ``?page=``)."""

# Past any list the site keeps. The database refuses an OFFSET beyond 64
# bits, so an unbounded one is a server error instead of an empty page.
MAX_OFFSET = 10_000_000


def clamp_offset(offset: int) -> int:
    """An offset the database accepts; past the end is an empty page."""
    return max(0, min(offset, MAX_OFFSET))

"""Plan from what the database holds, and read each row once.

The planner's helpers fill gaps as they go: a type without a recipe asks the
SDE host, an ore without yields asks ESI, a system without a cost index syncs
every index. That is right for one plan. The build planner's profit page
costs dozens of plans in one request, so it runs under `stored_data()`:
nothing calls out, and what several plans need is read once.
"""

from __future__ import annotations

import contextlib
import contextvars
from collections.abc import Hashable
from typing import Any, Callable, Dict, Optional

_ROWS: contextvars.ContextVar[Optional[Dict[Hashable, Any]]] = (
    contextvars.ContextVar("planner_stored_data", default=None)
)


@contextlib.contextmanager
def stored_data():
    """Call nothing outside, and let `read_once` keep what it reads."""
    if _ROWS.get() is not None:
        yield
        return
    token = _ROWS.set({})
    try:
        yield
    finally:
        _ROWS.reset(token)


def only_stored() -> bool:
    return _ROWS.get() is not None


def read_once(key: Hashable, load: Callable[[], Any]) -> Any:
    """`load()`, kept until the `stored_data()` block ends; outside one,
    loaded every time. Callers must not change the value."""
    rows = _ROWS.get()
    if rows is None:
        return load()
    if key not in rows:
        rows[key] = load()
    return rows[key]

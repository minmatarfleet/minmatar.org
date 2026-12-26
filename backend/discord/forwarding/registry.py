"""What each event's message is built from.

Sources register in their ``AppConfig.ready()``, so ``discord`` imports
neither ``fleets`` nor ``campaigns``.
"""

from __future__ import annotations

from typing import Callable

# What a rule still gets: kept up to date, left as last posted (a
# finished campaign), or nothing any more (its message goes).
LIVE = "live"
FROZEN = "frozen"
REVOKED = "revoked"

# event -> builder(rules) -> Discord message payload
BUILDERS: dict[str, Callable[[list], dict]] = {}
# event -> standing(row) -> LIVE, FROZEN or REVOKED
STANDINGS: dict[str, Callable] = {}


def register_board(
    event: str, builder: Callable[[list], dict], standing: Callable
) -> None:
    BUILDERS[event] = builder
    STANDINGS[event] = standing

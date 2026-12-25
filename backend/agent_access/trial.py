"""Try a save out and take it back, for an exact preview.

The website's own function runs inside a transaction that is rolled back, so
the preview shows what it would really save, and refuses what it would
refuse. Only for saves whose effects outside the database wait for the
commit: a rolled back transaction never sends those.
"""

from __future__ import annotations

from typing import Callable

from django.db import transaction


class _TriedOut(Exception):
    """Takes the trial save back."""


def tried(save: Callable[[], object], now: Callable[[], str]) -> str:
    """What `now` says once `save` has run. Nothing is kept."""
    after = ""
    try:
        with transaction.atomic():
            save()
            after = now()
            raise _TriedOut
    except _TriedOut:
        return after


def adding(
    add: Callable[[], object], words: Callable[[dict], str], nothing: str
) -> tuple[Callable[[], None], Callable[[], str], str]:
    """(save, now, after) for a change that adds something.

    `add` answers what the website made and `words` says it. Until it is
    saved, what is there now is `nothing`."""
    made: list = []

    def save() -> None:
        made[:] = [add()]

    def now() -> str:
        return words(made[0]) if made else nothing

    after = tried(save, now)
    made.clear()
    return save, now, after

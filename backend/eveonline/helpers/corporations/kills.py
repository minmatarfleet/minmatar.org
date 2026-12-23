"""Recent killmail involvement without touching killmail rows.

Killmail rows carry the full attacker and item JSON (several KB each), so
joining attackers to killmails to filter by time forces a random read of
every big row and took about a minute on production. The killmail_time
index already holds (killmail_time, id), so recent killmails come from an
index-only scan and attackers are matched against those ids instead.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from django.db.models import Count
from django.utils import timezone

from app.eve_time import month_bounds
from eveonline.models import EveCharacterKillmail, EveCharacterKillmailAttacker

ACTIVITY_DAYS = 90
_CHUNK = 5000


def full_months(now: datetime, count: int) -> list[datetime]:
    """Starts of the last ``count`` full EVE months, oldest first, then the
    start of the running month (where the last full one ends)."""
    starts = [month_bounds(now)[0]]
    for _ in range(count):
        starts.insert(0, month_bounds(starts[0] - timedelta(days=1))[0])
    return starts


class RecentKills:
    """Killmails from the last `days` that any of `character_ids` was on.

    Load once for every character you will ask about (e.g. all allied
    corps in a refresh run), then slice per corporation.

    ``months`` also loads that many full EVE months, which can start before
    ``days`` ago; only ``history`` reads them.
    """

    def __init__(
        self,
        character_ids,
        days: int = ACTIVITY_DAYS,
        months: int = 0,
        now: datetime | None = None,
    ):
        now = now or timezone.now()
        cutoff = now - timedelta(days=days)
        since = min(cutoff, full_months(now, months)[0]) if months else cutoff
        self._all_times = dict(
            EveCharacterKillmail.objects.filter(
                killmail_time__gte=since
            ).values_list("id", "killmail_time")
        )
        self.times = {
            killmail_id: when
            for killmail_id, when in self._all_times.items()
            if when >= cutoff
        }
        self._by_character: dict[int, set[int]] = defaultdict(set)
        self._history: dict[int, set[int]] = defaultdict(set)
        self._attackers: dict[int, int] | None = None
        ids = list({int(cid) for cid in character_ids if cid})
        if not self._all_times or not ids:
            return
        for chunk in _chunks(list(self._all_times), _CHUNK):
            rows = EveCharacterKillmailAttacker.objects.filter(
                killmail_id__in=chunk, character_id__in=ids
            ).values_list("killmail_id", "character_id")
            for killmail_id, character_id in rows:
                self._history[character_id].add(killmail_id)
                if killmail_id in self.times:
                    self._by_character[character_id].add(killmail_id)

    def history(self, character_id) -> list[tuple[int, datetime]]:
        """(killmail, time) for everything loaded, older months included."""
        return [
            (killmail_id, self._all_times[killmail_id])
            for killmail_id in self._history.get(character_id, ())
        ]

    def killmails_for(self, character_ids) -> set[int]:
        killmails: set[int] = set()
        for character_id in character_ids:
            killmails |= self._by_character.get(character_id, set())
        return killmails

    def kills_by_character(self, character_ids) -> dict[int, int]:
        return {
            character_id: len(self._by_character.get(character_id, ()))
            for character_id in character_ids
        }

    def attacker_counts(self, killmail_ids) -> dict[int, int]:
        """Total attackers on each killmail (every pilot, not just ours)."""
        if self._attackers is None:
            self._attackers = {}
            every = set().union(set(), *self._by_character.values())
            for chunk in _chunks(list(every), _CHUNK):
                rows = (
                    EveCharacterKillmailAttacker.objects.filter(
                        killmail_id__in=chunk
                    )
                    .values("killmail_id")
                    .annotate(attackers=Count("killmail_id"))
                    .values_list("killmail_id", "attackers")
                )
                self._attackers.update(rows)
        return {
            killmail_id: self._attackers.get(killmail_id, 0)
            for killmail_id in killmail_ids
        }


def _chunks(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start : start + size]

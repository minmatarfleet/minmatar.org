"""The timezones a corporation lists, the one with most pilots first."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from app.cache import CachedRollup
from eveonline.models import EveCharacter, EveCorporation
from timezones.brackets import BRACKETS_BY_CODE, REGIONS
from timezones.services import brackets_for

_LISTED = re.compile(rf"\b({'|'.join(REGIONS)})TZ\b", re.IGNORECASE)

# One small map for every corporation, so a list costs one cache read.
PILOTS = CachedRollup(
    key="corporation_timezone_pilots:v1",
    ttl=60 * 60,
    lock_key="corporation_timezone_pilots:refreshing",
    lock_ttl=60,
)


def listed_timezones(text: str | None) -> list[str]:
    """The regions named in a corporation's timezone text, in its order.
    Hours are optional: "AUTZ" alone and "EUTZ (1900-2200)" both count."""
    regions = [match.upper() for match in _LISTED.findall(text or "")]
    return list(dict.fromkeys(regions))


def region_pilots(brackets: dict[int, list[str]]) -> Counter:
    """region -> pilots holding any of its timezone brackets."""
    pilots = Counter()
    for codes in brackets.values():
        pilots.update(
            {
                BRACKETS_BY_CODE[code].region
                for code in codes
                if code in BRACKETS_BY_CODE
            }
        )
    return pilots


def _compute_pilots() -> dict[int, dict[str, int]]:
    """corporation id -> region -> pilots, for corporations that list any."""
    corporation_ids = EveCorporation.objects.exclude(timezones="").values_list(
        "corporation_id", flat=True
    )
    members = defaultdict(set)
    for corporation_id, user_id in EveCharacter.objects.filter(
        corporation_id__in=list(corporation_ids), user_id__isnull=False
    ).values_list("corporation_id", "user_id"):
        members[corporation_id].add(user_id)
    brackets = brackets_for(set().union(*members.values()))
    return {
        corporation_id: dict(
            region_pilots(
                {user: brackets[user] for user in users if user in brackets}
            )
        )
        for corporation_id, users in members.items()
    }


def timezone_pilots() -> dict[int, dict[str, int]]:
    """corporation id -> region -> pilots who play then (cached)."""
    return PILOTS.get_or_compute(_compute_pilots)


def prime_timezones(corporations: list[EveCorporation]) -> dict[int, list]:
    """corporation id -> the regions it lists, most pilots first."""
    listed = {
        corporation.corporation_id: listed_timezones(corporation.timezones)
        for corporation in corporations
    }
    # One region needs no order.
    if all(len(regions) < 2 for regions in listed.values()):
        return listed
    pilots = timezone_pilots()
    return {
        corporation_id: sorted(
            regions,
            key=lambda region, counts=pilots.get(
                corporation_id, {}
            ): -counts.get(region, 0),
        )
        for corporation_id, regions in listed.items()
    }

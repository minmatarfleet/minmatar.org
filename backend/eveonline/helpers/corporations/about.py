"""Rollups for the corporation About tab and the Members roster.

Everything here scans fleet attendance, corporation history, killmails and
tribe memberships, so it only runs inside the Celery stats refresh (see
stats_cache) and never in a page request.

Names shown are mains only: alts fold into their owner and are never named.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from django.db.models import Max
from django.utils import timezone
from eveuniverse.models import EveType

from app.eve_time import as_eve_time
from eveonline.helpers.characters.identity import (
    owner_user_ids,
    primary_refs_for_users,
)
from eveonline.helpers.corporations.kills import ACTIVITY_DAYS, RecentKills
from eveonline.helpers.corporations.prime_timezones import region_pilots
from eveonline.helpers.corporations.summary import ship_bucket
from eveonline.helpers.corporations.typical_month import (
    FULL_MONTHS,
    typical_month,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCharacterKillmailAttacker,
    EveCorporation,
)

from fleets.helpers.metrics import fleets_led_by_user, led_fleets
from fleets.helpers.private_visibility import private_hidden_q
from fleets.models import EveFleetInstanceMember
from tribes.models import TribeGroupMembership

# Private fleets stay out of corp pages until declassified.
_FLEET = "eve_fleet_instance__eve_fleet__"

WEEKS = 13
TOP_HULLS = 6
TOP_PILOTS = 5
# The tribe groups the corporation quiz counts, by name.
MINING_GROUPS = ("Mining",)
CAPITAL_GROUPS = ("Carriers", "Dreads", "Faxes")

TENURE_BANDS = (
    ("two_years", 730),
    ("one_year", 365),
    ("three_months", 91),
    ("new", 0),
)

# "AUTZ (10:00 - 13:00)" in the corp's free-text timezones field.
_PRIME_WINDOW = re.compile(
    r"\b(AU|EU|US)TZ\b\s*\(\s*(\d{1,2})(?::\d{2})?\s*[-–]\s*(\d{1,2})(?::\d{2})?\s*\)",
    re.IGNORECASE,
)


def corporation_about(
    corporation: EveCorporation,
    characters: list[EveCharacter],
    brackets: dict[int, list[str]],
    now: datetime | None = None,
    kills: RecentKills | None = None,
) -> dict:
    """The About tab's cached facts for one corporation. ``kills`` may be
    preloaded, with ``months=FULL_MONTHS``."""
    now = now or timezone.now()
    if kills is None:
        kills = RecentKills(
            [c.character_id for c in characters], months=FULL_MONTHS, now=now
        )
    owners = person_owners(characters)
    mains = _mains(owners)
    stints = _stint_starts([c.character_id for c in characters], corporation)
    founded = corporation.date_founded or _earliest(stints.values())
    cutoff = now - timedelta(days=ACTIVITY_DAYS)
    recent = list(
        EveFleetInstanceMember.objects.filter(
            character_id__in=list(owners),
            join_time__gte=cutoff,
        )
        .exclude(private_hidden_q(_FLEET))
        .values_list(
            "character_id",
            "join_time",
            "eve_fleet_instance_id",
            "eve_fleet_instance__eve_fleet_id",
            "ship_type_id",
            "solar_system_name",
        )
    )
    return {
        "founded": founded.isoformat() if founded else None,
        "home_system": _home_system(recent),
        "heatmap": _heatmap(kills, owners),
        "prime_windows": prime_windows(corporation.timezones, brackets),
        "tenure": _tenure(mains, stints, now),
        "hulls": _top_hulls(recent, owners),
        "typical_month": typical_month(owners, stints, kills, now),
        "leaderboards": _leaderboards(characters, owners, mains, now),
    }


def member_facts(
    characters: list[EveCharacter],
    corporation: EveCorporation,
    now: datetime | None = None,
) -> dict[int, dict]:
    """Per character: in-corp since and last fleet. Fleet counts and the
    top hull are per person (alts folded together, each fleet once), and
    repeated on every character that person owns."""
    now = now or timezone.now()
    ids = [c.character_id for c in characters]
    owners = person_owners(characters)
    stints = _stint_starts(ids, corporation)
    week_start = now - timedelta(weeks=WEEKS)
    cutoff = now - timedelta(days=ACTIVITY_DAYS)
    weeks: dict[int, list[set]] = defaultdict(
        lambda: [set() for _ in range(WEEKS)]
    )
    recent: dict[int, set] = defaultdict(set)
    hulls: dict[int, Counter] = defaultdict(Counter)
    rows = (
        EveFleetInstanceMember.objects.filter(
            character_id__in=ids,
            join_time__gte=min(week_start, cutoff),
        )
        .exclude(private_hidden_q(_FLEET))
        .values_list(
            "character_id",
            "join_time",
            "eve_fleet_instance_id",
            "ship_type_id",
        )
    )
    for character_id, join_time, instance_id, ship_type_id in rows:
        if join_time is None:
            continue
        owner = owners[character_id]
        if join_time >= cutoff:
            recent[owner].add(instance_id)
        if join_time >= week_start:
            age = (now - join_time).days // 7
            weeks[owner][max(0, WEEKS - 1 - age)].add(instance_id)
            if ship_type_id:
                hulls[owner][ship_type_id] += 1
    last = dict(
        EveFleetInstanceMember.objects.filter(character_id__in=ids)
        .values("character_id")
        .annotate(last=Max("join_time"))
        .values_list("character_id", "last")
    )
    all_types = set().union(set(), *(set(c) for c in hulls.values()))
    groups = dict(
        EveType.objects.filter(id__in=list(all_types)).values_list(
            "id", "eve_group__name"
        )
    )
    names = _type_names(all_types)
    top_hull = {}
    for owner, counter in hulls.items():
        top_hull[owner] = next(
            (
                type_id
                for type_id, _ in counter.most_common()
                if ship_bucket(groups.get(type_id), type_id) is not None
            ),
            None,
        )
    facts = {}
    for character_id in ids:
        owner = owners[character_id]
        top = top_hull.get(owner)
        facts[character_id] = {
            "corp_joined_at": iso_or_none(stints.get(character_id)),
            "last_fleet_at": iso_or_none(last.get(character_id)),
            "person_fleets_90d": len(recent.get(owner, ())),
            "weekly_fleets": (
                [len(week) for week in weeks[owner]]
                if owner in weeks
                else [0] * WEEKS
            ),
            "top_hull_id": top,
            "top_hull_name": names.get(top) if top else None,
        }
    return facts


def prime_windows(
    text: str | None, brackets: dict[int, list[str]]
) -> list[dict]:
    """Prime-time windows parsed from the corp's timezone text, with the
    number of members holding a timezone bracket in that region (USTZ or
    USTZ+ for US, and so on; see timezones.brackets)."""
    if not text:
        return []
    pilots = region_pilots(brackets)
    windows = []
    seen = set()
    for match in _PRIME_WINDOW.finditer(text):
        zone = match.group(1).upper()
        start, end = int(match.group(2)) % 24, int(match.group(3)) % 24
        if zone in seen or start == end:
            continue
        seen.add(zone)
        windows.append(
            {
                "zone": zone,
                "start_hour": start,
                "end_hour": end,
                "pilots": pilots.get(zone, 0),
            }
        )
    return windows


def person_owners(characters: list[EveCharacter]) -> dict[int, int]:
    """character_id -> owning user id, or -character_id when unlinked, so
    alts fold together and unlinked characters count as their own person."""
    linked = owner_user_ids(c.character_id for c in characters)
    return {
        c.character_id: linked.get(c.character_id, -c.character_id)
        for c in characters
    }


def _mains(owners: dict[int, int]) -> dict[int, tuple[int, str]]:
    """user id -> (character id, name) of their main, only when the main is
    in this corporation."""
    return {
        user_id: main
        for user_id, main in primary_refs_for_users(
            owner for owner in owners.values() if owner > 0
        ).items()
        if main[0] in owners
    }


def _stint_starts(
    character_ids: list[int], corporation: EveCorporation
) -> dict[int, datetime]:
    """Start of each character's current stint in this corporation."""
    return dict(
        EveCharacterCorporationHistory.objects.filter(
            character__character_id__in=character_ids,
            corporation_id=corporation.corporation_id,
        )
        .values("character__character_id")
        .annotate(start=Max("start_date"))
        .values_list("character__character_id", "start")
    )


def _tenure(mains, stints, now) -> dict:
    days = [
        (now - stints[character_id]).days
        for character_id, _ in mains.values()
        if character_id in stints
    ]
    bands = {key: 0 for key, _ in TENURE_BANDS}
    for value in days:
        for key, floor in TENURE_BANDS:
            if value >= floor:
                bands[key] += 1
                break
    return {
        "mains": len(days),
        "average_days": round(sum(days) / len(days)) if days else None,
        "bands": [
            {"key": key, "count": bands[key]} for key, _ in TENURE_BANDS
        ],
    }


def _home_system(recent) -> dict | None:
    systems = Counter(row[5] for row in recent if row[5])
    if not systems:
        return None
    name, count = systems.most_common(1)[0]
    return {"name": name, "share": round(count / sum(systems.values()), 2)}


def _heatmap(kills: RecentKills, character_ids) -> list[list[int]]:
    """Killmails per EVE-time weekday (rows) and hour, each counted once
    however many members were on it."""
    grid = [[0] * 24 for _ in range(7)]
    for killmail_id in kills.killmails_for(character_ids):
        when = as_eve_time(kills.times[killmail_id])
        grid[when.weekday()][when.hour] += 1
    return grid


def _top_hulls(recent, owners) -> list[dict]:
    pilots: dict[int, set] = defaultdict(set)
    for character_id, _, _, _, ship_type_id, _ in recent:
        if ship_type_id:
            pilots[ship_type_id].add(owners.get(character_id))
    groups = dict(
        EveType.objects.filter(id__in=list(pilots)).values_list(
            "id", "eve_group__name"
        )
    )
    ranked = sorted(
        (
            (len(people), type_id)
            for type_id, people in pilots.items()
            if ship_bucket(groups.get(type_id), type_id) is not None
        ),
        key=lambda item: (-item[0], item[1]),
    )[:TOP_HULLS]
    names = _type_names({type_id for _, type_id in ranked})
    return [
        {"type_id": type_id, "name": names.get(type_id, ""), "pilots": count}
        for count, type_id in ranked
    ]


def _leaderboards(characters, owners, mains, now) -> dict:
    """All-time fleets flown, kills and fleets led by the corp's current
    pilots. Attackers are read without joining killmail rows (see kills)."""
    ids = [c.character_id for c in characters]
    attended = (
        EveFleetInstanceMember.objects.filter(character_id__in=ids)
        .exclude(private_hidden_q(_FLEET))
        .values_list("character_id", "eve_fleet_instance_id")
    )
    fleets: dict[int, set] = defaultdict(set)
    for character_id, instance_id in attended:
        fleets[owners[character_id]].add(instance_id)
    attacked = EveCharacterKillmailAttacker.objects.filter(
        character_id__in=ids
    ).values_list("character_id", "killmail_id")
    killmails: dict[int, set] = defaultdict(set)
    for character_id, killmail_id in attacked:
        killmails[owners[character_id]].add(killmail_id)
    led = Counter(
        dict(
            fleets_led_by_user(
                led_fleets(end=now).filter(created_by_id__in=list(mains))
            ).values_list("created_by_id", "fleet_count")
        )
    )
    return {
        "fleets": _ranked({o: len(v) for o, v in fleets.items()}, mains),
        "kills": _ranked({o: len(v) for o, v in killmails.items()}, mains),
        "fleets_led": _ranked(dict(led), mains),
    }


def _ranked(values: dict[int, int], mains) -> list[dict]:
    """Top people by value, named by their main. People without a main in
    this corporation are left out rather than named by an alt."""
    rows = [
        (value, owner)
        for owner, value in values.items()
        if value > 0 and owner in mains
    ]
    rows.sort(key=lambda item: (-item[0], mains[item[1]][1].lower()))
    return [
        {
            "character_id": mains[owner][0],
            "character_name": mains[owner][1],
            "value": value,
        }
        for value, owner in rows[:TOP_PILOTS]
    ]


def activity_pilots(
    characters: list[EveCharacter], kills: RecentKills
) -> dict[str, int]:
    """How many people mine, fly capitals and fly black ops. The first two
    are members of the tribe groups; black ops is whoever was on a recent
    kill in a black ops ship, because that group's roster is hidden."""
    owners = person_owners(characters)
    return {
        "mining": _tribe_pilots(owners, MINING_GROUPS),
        "capitals": _tribe_pilots(owners, CAPITAL_GROUPS),
        "black_ops": _black_ops_pilots(owners, kills),
    }


def _tribe_pilots(owners: dict[int, int], group_names) -> int:
    return (
        TribeGroupMembership.objects.filter(
            user_id__in={owner for owner in owners.values() if owner > 0},
            status=TribeGroupMembership.STATUS_ACTIVE,
            tribe_group__name__in=group_names,
            # Groups with a hidden roster are not counted per corporation.
            tribe_group__roster_hidden=False,
        )
        .values("user_id")
        .distinct()
        .count()
    )


def _black_ops_pilots(owners: dict[int, int], kills: RecentKills) -> int:
    ships = list(
        EveType.objects.filter(eve_group__name="Black Ops").values_list(
            "id", flat=True
        )
    )
    # Attackers are read without joining killmail rows (see kills).
    rows = EveCharacterKillmailAttacker.objects.filter(
        character_id__in=list(owners), ship_type_id__in=ships
    ).values_list("character_id", "killmail_id")
    return len(
        {
            owners[character_id]
            for character_id, killmail_id in rows
            # Registered pilots only, like the head count it is compared with.
            if killmail_id in kills.times and owners[character_id] > 0
        }
    )


def _type_names(type_ids) -> dict[int, str]:
    if not type_ids:
        return {}
    return dict(
        EveType.objects.filter(id__in=list(type_ids)).values_list("id", "name")
    )


def _earliest(values) -> datetime | None:
    values = [v for v in values if v]
    return min(values) if values else None


def iso_or_none(value) -> str | None:
    return value.isoformat() if value else None

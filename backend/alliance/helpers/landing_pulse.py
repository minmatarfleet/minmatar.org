"""
Public "heartbeat" for the homepage (/).

Killmails are live: they are public on zKillboard the moment they happen.
Fleets and voice comms run 60 minutes behind, so the page never says that
the alliance is forming or on comms right now. Kills name a region, never a
system; comms lines never name a channel; fleets appear only after they end.

The rollup is cached: the cheap 24-hour/7-day part for five minutes and the
30-day part (timezone chart, month moments) for an hour. Freight totals use
the current route visibility on each request.
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMinute
from django.utils import timezone

from app.cache import CachedRollup, cache_get, cache_set
from campaigns.models import SiteKind
from campaigns.services.sites import payout_site_kind
from discord.models import DiscordChannelActivityRecord
from eveonline.client import live_esi_allowed
from eveonline.constants import (
    AMARR_FACTION_ID,
    CALDARI_FACTION_ID,
    GALLENTE_FACTION_ID,
    FL33T_MEMBER_ALLIANCE_IDS,
    MINMATAR_FACTION_ID,
)
from eveonline.helpers.characters.identity import (
    primary_characters_for_characters,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterIndustryJob,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EveCharacterMiningDelta,
    EveCorporation,
    EveCorporationContract,
    EveCharacterFwLpPayout,
    FwPayoutEventCode,
)
from eveuniverse.models import EveSolarSystem, EveType
from feed.helpers.eve_names import resolve_entity_names
from feed.models import FeedKillmail
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember
from freight.models import FREIGHT_CONTRACT_TYPE, visible_freight_contracts

logger = logging.getLogger(__name__)

DELAY = timedelta(minutes=60)
UNDISCLOSED = "Undisclosed Character"
FAST = CachedRollup(
    key="alliance:landing_pulse:fast:v3",
    ttl=300,
    lock_key="alliance:landing_pulse:fast:lock",
    lock_ttl=60,
)
SLOW = CachedRollup(
    key="alliance:landing_pulse:slow:v2",
    ttl=3600,
    lock_key="alliance:landing_pulse:slow:lock",
    lock_ttl=120,
)

MAX_EVENTS = 60
# A kill or loss reads as a fleet fight ("fought X and won") only when a fleet
# this big was involved; smaller gangs and solo read "killed a Rifter".
LARGE_FLEET_PILOTS = 10

FACTION_MILITIA_NAMES = {
    CALDARI_FACTION_ID: "the Caldari Militia",
    MINMATAR_FACTION_ID: "the Minmatar Militia",
    AMARR_FACTION_ID: "the Amarr Militia",
    GALLENTE_FACTION_ID: "the Gallente Militia",
    500010: "the Guristas",
    500011: "the Angel Cartel",
}

SITE_ACTIONS = {
    "complex": "captured a complex",
    "supply_cache": "ran a supply cache site",
    "advantage_site": "ran an advantage site",
}
DEFAULT_SITE_ACTION = "ran a warzone site"


@dataclass
class Event:
    """One feed line: "<pilot> <verb> <subject> <tail>". The subject (a ship,
    an ore or the side we fought) gets an icon from the EVE image server, so
    it is kept apart from the words around it."""

    occurred_at: datetime
    kind: str
    character_id: int | None
    verb: str
    subject: str = ""
    subject_type: str = ""
    subject_id: int = 0
    tail: str = ""
    others: int = 0
    region: str = ""
    # A large-fleet line ("fought X and won"); the hero's Live band leaves
    # these to the week table's Fleet activity tab.
    group: bool = False
    # Shown on hover over the subject: the ores of a many-ore mining line.
    detail: str = ""
    # m³ for a mining line, ISK destroyed for a fight, LP paid for a
    # warzone site (the week table's last column).
    amount: int = 0
    # A mining line names the owner's main; this is set when another of
    # their characters did the mining (which one is never shown).
    on_alt: bool = False
    # A mining line outside high sec hides who mined (no name, no
    # portrait): it would show where a pilot can be caught.
    undisclosed: bool = False

    @property
    def action(self) -> str:
        return " ".join(p for p in (self.verb, self.subject, self.tail) if p)


# --------------------------------------------------------------------------
# Small lookups
# --------------------------------------------------------------------------


def _kills_q():
    """Killmails where the victim is not one of ours (FL33T or BUILD)."""
    return Q(victim_alliance_id__isnull=True) | ~Q(
        victim_alliance_id__in=FL33T_MEMBER_ALLIANCE_IDS
    )


def _character_names(character_ids) -> dict[int, str]:
    ids = {int(c) for c in character_ids if c}
    if not ids:
        return {}
    return {
        cid: name
        for cid, name in EveCharacter.objects.filter(
            character_id__in=ids
        ).values_list("character_id", "character_name")
        if name
    }


ENTITY_NAMES_SECONDS = 24 * 60 * 60


def _entity_names(alliance_ids, corporation_ids) -> dict[int, str]:
    names: dict[int, str] = {}
    alliance_ids = {int(a) for a in alliance_ids if a}
    corporation_ids = {int(c) for c in corporation_ids if c}
    if alliance_ids:
        names.update(
            {
                aid: name
                for aid, name in EveAlliance.objects.filter(
                    alliance_id__in=alliance_ids
                ).values_list("alliance_id", "name")
                if name
            }
        )
    if corporation_ids:
        names.update(
            {
                cid: name
                for cid, name in EveCorporation.objects.filter(
                    corporation_id__in=corporation_ids
                ).values_list("corporation_id", "name")
                if name
            }
        )
    missing = (alliance_ids | corporation_ids) - names.keys()
    if missing and live_esi_allowed():
        # Rebuilt every two minutes from the same week of enemies: ask ESI
        # for each name once a day, not on every build.
        key = f"alliance:landing_names:v1:{timezone.now():%Y-%m-%d}"
        known = cache_get(key) or {}
        names.update({i: known[i] for i in missing & known.keys()})
        missing -= known.keys()
    if missing and live_esi_allowed():
        try:
            resolved = {
                k: v
                for k, v in resolve_entity_names(missing).items()
                if not v.startswith("Entity ")
            }
            names.update(resolved)
            cache_set(key, {**known, **resolved}, ENTITY_NAMES_SECONDS)
        except Exception:  # pylint: disable=broad-except
            # Names are decoration: the line still reads "won a fight".
            logger.warning("Landing pulse name lookup failed", exc_info=True)
    return names


# Wormhole regions (A-R00001 ... ) read as one place, "J-space".
WORMHOLE_REGIONS = range(11000000, 12000000)
J_SPACE = "J-space"
# EVE shows security rounded to one place: 0.45 and up is high sec.
HIGH_SEC_MIN = 0.45


def _systems(system_ids) -> dict[int, tuple[str, bool]]:
    """System id -> (region name, high sec?). Wormhole regions read
    "J-space". A system not in the universe tables is left out."""
    ids = {int(s) for s in system_ids if s}
    if not ids:
        return {}
    return {
        sid: (
            J_SPACE if region_id in WORMHOLE_REGIONS else region or "",
            (security or 0) >= HIGH_SEC_MIN,
        )
        for sid, region_id, region, security in EveSolarSystem.objects.filter(
            id__in=ids
        ).values_list(
            "id",
            "eve_constellation__eve_region_id",
            "eve_constellation__eve_region__name",
            "security_status",
        )
    }


def _region_names_for_systems(system_ids) -> dict[int, str]:
    return {sid: region for sid, (region, _) in _systems(system_ids).items()}


def _type_names(type_ids) -> dict[int, str]:
    ids = {int(t) for t in type_ids if t}
    if not ids:
        return {}
    return dict(EveType.objects.filter(id__in=ids).values_list("id", "name"))


def _duration_words(seconds: float) -> str:
    minutes = int(round(seconds / 60))
    if minutes < 90:
        return f"{minutes} minutes"
    hours = round(minutes / 60 * 2) / 2
    if hours == int(hours):
        hours = int(hours)
    return f"{hours} hours"


# --------------------------------------------------------------------------
# Totals
# --------------------------------------------------------------------------


def _distinct_killmail_times(start, end, kills=True):
    qs = EveCharacterKillmail.objects.filter(
        killmail_time__gte=start, killmail_time__lt=end
    )
    qs = qs.filter(_kills_q()) if kills else qs.exclude(_kills_q())
    seen: dict[int, datetime] = {}
    for killmail_id, when in qs.values_list("killmail_id", "killmail_time"):
        seen.setdefault(killmail_id, when)
    return seen


def _voice_peak(start, end):
    row = (
        DiscordChannelActivityRecord.objects.filter(
            activity_type=DiscordChannelActivityRecord.VOICE_MINUTE,
            created_on__gte=start,
            created_on__lt=end,
        )
        .annotate(minute=TruncMinute("created_on"))
        .values("minute")
        .annotate(pilots=Count("username", distinct=True))
        .order_by("-pilots", "minute")
        .first()
    )
    if not row:
        return 0, None
    return row["pilots"], row["minute"]


def _freight(end: datetime) -> dict:
    contracts = EveCorporationContract.objects.filter(
        type=FREIGHT_CONTRACT_TYPE,
        status="finished",
        date_completed__gte=end - timedelta(days=7),
        date_completed__lt=end,
    )
    last_day = Q(date_completed__gte=end - timedelta(hours=24))
    totals = visible_freight_contracts(contracts, None).aggregate(
        week_count=Count("contract_id"),
        week_volume=Sum("volume"),
        day_count=Count("contract_id", filter=last_day),
        day_volume=Sum("volume", filter=last_day),
    )
    return {
        "day": {
            "freight_contracts": totals["day_count"],
            "freight_volume": round(totals["day_volume"] or 0),
        },
        "week": {
            "freight_contracts": totals["week_count"],
            "freight_volume": round(totals["week_volume"] or 0),
        },
    }


def _industry_jobs(start, end) -> int:
    return EveCharacterIndustryJob.objects.filter(
        end_date__gte=start, end_date__lt=end
    ).count()


def _site_payouts(start, end) -> list[tuple]:
    """``(when, character id, site kind, system id, LP)`` for every warzone
    site a pilot was paid for in the window.

    Read from the LP payout notifications themselves, not from campaign
    completions: those exist only while a campaign is live, so
    with no campaign running the warzone read as empty.
    """
    kinds = dict(
        FwPayoutEventCode.objects.values_list("event_code", "site_kind")
    )
    rows = (
        EveCharacterFwLpPayout.objects.filter(
            occurred_at__gte=start, occurred_at__lt=end
        )
        .exclude(notification_type__endswith="Kill")
        .values_list(
            "occurred_at",
            "character__character_id",
            "event_code",
            "location_id",
            "amount_lp",
        )
    )
    sites = []
    for when, character_id, code, system_id, amount in rows:
        kind = payout_site_kind(kinds.get(code, SiteKind.UNKNOWN), amount)
        if kind == SiteKind.KILL:
            continue
        sites.append((when, character_id, kind, system_id, amount))
    return sites


def _sites(start, end):
    rows = _site_payouts(start, end)
    complexes = sum(1 for row in rows if row[2] == SiteKind.COMPLEX)
    return len(rows), complexes


def _mined_volume(start, end) -> float:
    """m³ of ore the ledger syncs saw mined in the window."""
    return sum(
        (volume or 0) * quantity
        for volume, quantity in EveCharacterMiningDelta.objects.filter(
            observed_at__gte=start, observed_at__lt=end
        ).values_list("eve_type__volume", "quantity")
    )


def _day_totals(start, end) -> dict:
    sites, complexes = _sites(start, end)
    return {
        "ships_destroyed": len(_distinct_killmail_times(start, end)),
        "ships_lost": len(_distinct_killmail_times(start, end, kills=False)),
        "warzone_sites": sites,
        "complexes": complexes,
        "industry_jobs": _industry_jobs(start, end),
        "mined_volume": round(_mined_volume(start, end)),
    }


def _week_totals(start, end) -> dict:
    sites, complexes = _sites(start, end)
    # Fleets and comms are held back an hour; everything else is live.
    peak, peak_at = _voice_peak(start - DELAY, end - DELAY)
    return {
        "ships_destroyed": len(_distinct_killmail_times(start, end)),
        "warzone_sites": sites,
        "complexes": complexes,
        "fleets": EveFleet.objects.filter(
            start_time__gte=start - DELAY, start_time__lt=end - DELAY
        ).count(),
        "peak_comms": peak,
        "peak_comms_at": peak_at,
        "industry_jobs": _industry_jobs(start, end),
    }


def _hourly_kills(end) -> list[dict]:
    """24 hourly buckets of kills, oldest first, ending at ``end``."""
    top = end.replace(minute=0, second=0, microsecond=0)
    start = top - timedelta(hours=23)
    buckets = [
        {"hour": (start + timedelta(hours=i)).hour, "kills": 0}
        for i in range(24)
    ]
    for when in _distinct_killmail_times(start, end).values():
        index = int((when - start).total_seconds() // 3600)
        if 0 <= index < 24:
            buckets[index]["kills"] += 1
    return buckets


def _timezone_kills(end) -> list[dict]:
    """Average kills per EVE hour of day over the last 30 days."""
    start = end - timedelta(days=30)
    per_hour = Counter(
        when.hour for when in _distinct_killmail_times(start, end).values()
    )
    return [
        {"hour": hour, "average_kills": round(per_hour.get(hour, 0) / 30, 1)}
        for hour in range(24)
    ]


# --------------------------------------------------------------------------
# Month moments
# --------------------------------------------------------------------------


def _moments(end) -> list[dict]:
    start = end - timedelta(days=30)
    moments: list[dict] = []

    per_day = Counter(
        when.date() for when in _distinct_killmail_times(start, end).values()
    )
    if per_day:
        day, kills = per_day.most_common(1)[0]
        moments.append(
            {
                "kind": "record",
                "occurred_at": datetime.combine(
                    day, datetime.min.time(), tzinfo=end.tzinfo
                ),
                "title": "Biggest day of the month",
                "value": kills,
                "unit": "ships destroyed",
            }
        )

    peak, peak_at = _voice_peak(start - DELAY, end - DELAY)
    if peak and peak_at:
        moments.append(
            {
                "kind": "comms",
                "occurred_at": peak_at,
                "title": "Busiest night on comms this month",
                "value": peak,
                "unit": "pilots at once",
            }
        )

    by_day = Counter(row[0].date() for row in _site_payouts(start, end))
    if by_day:
        day, count = by_day.most_common(1)[0]
        moments.append(
            {
                "kind": "warzone",
                "occurred_at": datetime.combine(
                    day, datetime.min.time(), tzinfo=end.tzinfo
                ),
                "title": "Busiest day in the warzone",
                "value": count,
                "unit": "warzone sites run",
            }
        )

    longest_seconds, longest_end = 0.0, None
    for instance in EveFleetInstance.objects.filter(
        end_time__gte=start - DELAY,
        end_time__lt=end - DELAY,
        start_time__isnull=False,
    ).only("start_time", "end_time"):
        length = (instance.end_time - instance.start_time).total_seconds()
        if length > longest_seconds:
            longest_seconds, longest_end = length, instance.end_time
    if longest_end and longest_seconds >= 3600:
        words = _duration_words(longest_seconds)
        moments.append(
            {
                "kind": "fleet",
                "occurred_at": longest_end,
                "title": f"Longest fleet of the month: {words}",
                "value": round(longest_seconds / 3600, 1),
                "unit": "hours undocked",
            }
        )

    moments.sort(key=lambda m: m["occurred_at"], reverse=True)
    return moments


# --------------------------------------------------------------------------
# Pilot events
# --------------------------------------------------------------------------


def _is_loss(row) -> bool:
    """Ours includes Minmatar Fleet Associates (BUILD), the alt alliance."""
    return row["victim_alliance_id"] in FL33T_MEMBER_ALLIANCE_IDS


def _killmail_groups(start, end) -> dict[int, list[dict]]:
    """Our killmails in the window, one row per pilot of ours on each.

    The ESI killmail sync stores every registered character's mails but runs
    hours behind (each character's ESI list is cached and polled in turn);
    the zKill feed has a mail about two minutes after it happens but keeps
    only the warzone and tracked fleets. Both, by killmail id, so the page is
    fresh without missing anything.
    """
    by_killmail: dict[int, list[dict]] = defaultdict(list)
    for row in EveCharacterKillmail.objects.filter(
        killmail_time__gte=start, killmail_time__lt=end
    ).values(
        "id",
        "killmail_id",
        "killmail_time",
        "solar_system_id",
        "victim_character_id",
        "victim_corporation_id",
        "victim_alliance_id",
        "victim_faction_id",
        "ship_type_id",
        "character__character_id",
    ):
        by_killmail[row["killmail_id"]].append(row)
    for killmail_id, rows in _feed_rows(start, end).items():
        if killmail_id not in by_killmail:
            by_killmail[killmail_id] = rows
    return by_killmail


def _feed_rows(start, end) -> dict[int, list[dict]]:
    """Feed mails with FL33T or BUILD on them, shaped like ESI sync rows.
    The row ``id`` is "feed:<killmail id>" and the row carries its own
    ``attackers``, since there are no EveCharacterKillmailAttacker rows."""
    by_killmail: dict[int, list[dict]] = {}
    for (
        killmail_id,
        when,
        system_id,
        ship_type_id,
        attackers,
        victim_character_id,
        victim_corporation_id,
        victim_alliance_id,
        victim_faction_id,
    ) in FeedKillmail.objects.filter(
        killmail_time__gte=start, killmail_time__lt=end
    ).values_list(
        "killmail_id",
        "killmail_time",
        "solar_system_id",
        "victim_ship_type_id",
        "attacker_summary",
        "victim_character_id",
        "victim_corporation_id",
        "victim_alliance_id",
        "victim_faction_id",
    ):
        ours = sorted(
            {
                a["character_id"]
                for a in attackers or []
                if a.get("character_id")
                and a.get("alliance_id") in FL33T_MEMBER_ALLIANCE_IDS
            }
        )
        if (
            not ours
            and victim_alliance_id in FL33T_MEMBER_ALLIANCE_IDS
            and victim_character_id
        ):
            ours = [victim_character_id]
        if not ours:
            continue
        by_killmail[killmail_id] = [
            {
                "id": f"feed:{killmail_id}",
                "killmail_id": killmail_id,
                "killmail_time": when,
                "solar_system_id": system_id,
                "victim_character_id": victim_character_id,
                "victim_corporation_id": victim_corporation_id,
                "victim_alliance_id": victim_alliance_id,
                "victim_faction_id": victim_faction_id,
                "ship_type_id": ship_type_id,
                "character__character_id": character_id,
                "attackers": attackers or [],
            }
            for character_id in ours
        ]
    return by_killmail


def _count_side(sides, factions, key, alliance_id, corporation_id, faction_id):
    if alliance_id in FL33T_MEMBER_ALLIANCE_IDS:
        return
    if alliance_id:
        sides[key][("alliance", alliance_id)] += 1
    elif corporation_id:
        sides[key][("corporation", corporation_id)] += 1
    if faction_id:
        factions[key][faction_id] += 1


def _attacker_sides(losses):
    """Per loss (a first row of each lost mail, keyed by its ``id``): who
    killed us, counted by alliance (or corporation) and by faction, so the
    line can name the biggest side."""
    sides: dict = defaultdict(Counter)
    factions: dict = defaultdict(Counter)
    for row_id, *attacker in EveCharacterKillmailAttacker.objects.filter(
        killmail_id__in=[r["id"] for r in losses if "attackers" not in r]
    ).values_list(
        "killmail_id", "alliance_id", "corporation_id", "faction_id"
    ):
        _count_side(sides, factions, row_id, *attacker)
    for row in losses:
        for a in row.get("attackers", ()):
            _count_side(
                sides,
                factions,
                row["id"],
                a.get("alliance_id"),
                a.get("corporation_id"),
                a.get("faction_id"),
            )
    return sides, factions


def _large_fleet_windows(start, end) -> dict[int, list[tuple]]:
    """Character -> (start, end) of each fleet of LARGE_FLEET_PILOTS or more
    they were in that overlaps the window. A fleet still running ends now."""
    instances = {
        row["id"]: row
        for row in EveFleetInstance.objects.filter(
            Q(end_time__isnull=True) | Q(end_time__gte=start),
            start_time__isnull=False,
            start_time__lt=end,
        )
        .annotate(
            pilots=Count("evefleetinstancemember__character_id", distinct=True)
        )
        .filter(pilots__gte=LARGE_FLEET_PILOTS)
        .values("id", "start_time", "end_time")
    }
    windows: dict[int, list[tuple]] = defaultdict(list)
    for instance_id, character_id in EveFleetInstanceMember.objects.filter(
        eve_fleet_instance_id__in=instances.keys()
    ).values_list("eve_fleet_instance_id", "character_id"):
        row = instances[instance_id]
        windows[character_id].append(
            (row["start_time"], row["end_time"] or end)
        )
    return windows


def _in_large_fleet(character_ids, when, windows) -> bool:
    return any(
        start <= when <= finish
        for character_id in character_ids
        for start, finish in windows.get(character_id, ())
    )


def _article(name: str) -> str:
    return "an" if name[:1].lower() in "aeiou" else "a"


def _biggest(counter: Counter | None):
    if not counter:
        return None
    return counter.most_common(1)[0][0]


def _victim_entity(first) -> tuple[str, int]:
    if first["victim_alliance_id"]:
        return "alliance", first["victim_alliance_id"]
    if first["victim_corporation_id"]:
        return "corporation", first["victim_corporation_id"]
    return "", 0


def _entity_subject(key, names, faction_id) -> tuple[str, str, int]:
    """The side we fought as (name, subject_type, subject_id); a militia when
    no alliance or corporation name is known."""
    if key and names.get(key[1]):
        return names[key[1]], key[0], key[1]
    militia = FACTION_MILITIA_NAMES.get(faction_id)
    if militia:
        return militia, "faction", faction_id
    return "", "", 0


def _combat_events(start, end, by_killmail=None) -> list[Event]:
    """Pass ``by_killmail`` when the caller already read the window."""
    if by_killmail is None:
        by_killmail = _killmail_groups(start, end)
    if not by_killmail:
        return []
    firsts = [group[0] for group in by_killmail.values()]
    sides, factions = _attacker_sides(
        [first for first in firsts if _is_loss(first)]
    )
    keys = {
        _victim_entity(first) for first in firsts if not _is_loss(first)
    } | {_biggest(counter) for counter in sides.values()}
    keys = {k for k in keys if k and k[1]}
    names = _entity_names(
        (k[1] for k in keys if k[0] == "alliance"),
        (k[1] for k in keys if k[0] == "corporation"),
    )
    regions = _region_names_for_systems(f["solar_system_id"] for f in firsts)
    ships = _type_names(f["ship_type_id"] for f in firsts)
    fleets = _large_fleet_windows(start, end)

    events: list[Event] = []
    for group in by_killmail.values():
        first = group[0]
        ours = sorted({r["character__character_id"] for r in group})
        region = regions.get(first["solar_system_id"], "")
        loss = _is_loss(first)
        pilots = [first["victim_character_id"]] if loss else ours
        pilot = (first["victim_character_id"] or ours[0]) if loss else ours[0]
        large = len(ours) >= LARGE_FLEET_PILOTS or _in_large_fleet(
            pilots, first["killmail_time"], fleets
        )
        if not large:
            # Small gang or solo: just the hull.
            ship = ships.get(first["ship_type_id"], "") or "ship"
            verb = "lost" if loss else "killed"
            events.append(
                Event(
                    first["killmail_time"],
                    "loss" if loss else "kill",
                    pilot,
                    f"{verb} {_article(ship)}",
                    ship,
                    "type",
                    first["ship_type_id"],
                    others=0 if loss else len(ours) - 1,
                    region=region,
                )
            )
            continue
        if loss:
            subject, subject_type, subject_id = _entity_subject(
                _biggest(sides.get(first["id"])),
                names,
                _biggest(factions.get(first["id"])),
            )
            tail = "and went down swinging"
        else:
            subject, subject_type, subject_id = _entity_subject(
                _victim_entity(first), names, first["victim_faction_id"]
            )
            tail = "and won"
        if subject:
            verb = "fought"
        else:
            verb, tail = ("went down swinging" if loss else "won a fight"), ""
        events.append(
            Event(
                first["killmail_time"],
                "loss" if loss else "kill",
                pilot,
                verb,
                subject,
                subject_type,
                subject_id,
                tail,
                others=0 if loss else len(ours) - 1,
                region=region,
                group=True,
            )
        )
    return events


def _site_events(start, end) -> list[Event]:
    rows = _site_payouts(start, end)
    regions = _region_names_for_systems(r[3] for r in rows)
    return [
        Event(
            when,
            "site",
            character_id,
            SITE_ACTIONS.get(kind, DEFAULT_SITE_ACTION),
            region=regions.get(system_id, ""),
            amount=amount_lp or 0,
        )
        for when, character_id, kind, system_id, amount_lp in rows
    ]


# "Scordite III-Grade", "Moissanite X-Grade" and "Compressed Scordite" all
# read as one ore.
_ORE_GRADE = re.compile(r"\s+[IVX]+-Grade$")


def _ore_family(name: str) -> str:
    return _ORE_GRADE.sub("", name or "").removeprefix("Compressed ").strip()


def _mining_events(start, end) -> list[Event]:
    """What each ledger sync saw a pilot mine: one line per pilot and sync,
    the total m³ of one ore, or of "N ores" with the ores in ``detail``.

    The line names the owner's main, never the character that mined: which
    characters are someone's mining alts is not public. Each character
    keeps its own line, marked ``on_alt`` when it is not the main.

    Outside high sec (or in a system we can't place) the line is
    ``undisclosed``: no pilot at all, only what was mined and where."""
    rows = list(
        EveCharacterMiningDelta.objects.filter(
            observed_at__gte=start, observed_at__lt=end
        ).values_list(
            "observed_at",
            "character__character_id",
            "eve_type_id",
            "eve_type__name",
            "eve_type__volume",
            "quantity",
            "solar_system_id",
        )
    )
    systems = _systems(r[6] for r in rows)
    mains = {
        character_id: int(main.character_id)
        for character_id, main in primary_characters_for_characters(
            r[1] for r in rows
        ).items()
    }
    batches: dict[tuple, dict] = {}
    for when, character_id, type_id, ore, volume, quantity, sid in rows:
        key = (character_id, when.replace(second=0, microsecond=0))
        batch = batches.setdefault(
            key, {"when": when, "sid": sid, "ores": Counter(), "names": {}}
        )
        batch["ores"][type_id] += (volume or 0) * quantity
        batch["names"][type_id] = ore
    events = []
    for (character_id, _), batch in batches.items():
        m3 = sum(batch["ores"].values())
        if m3 < 1:
            continue
        families: Counter = Counter()
        for type_id, volume in batch["ores"].items():
            families[_ore_family(batch["names"][type_id])] += volume
        top_type = batch["ores"].most_common(1)[0][0]
        named = [family for family, _ in families.most_common()]
        # One ore reads "of Veldspar"; several read "of 4 ores", with the
        # ores (biggest first) on hover, so the line stays on one row.
        region, high_sec = systems.get(batch["sid"], ("", False))
        main_id = mains.get(character_id, character_id) if high_sec else 0
        events.append(
            Event(
                batch["when"],
                "mining",
                main_id,
                f"mined {round(m3):,} m³ of",
                named[0] if len(named) == 1 else f"{len(named)} ores",
                "type",
                top_type,
                region=region,
                detail="" if len(named) == 1 else ", ".join(named),
                amount=round(m3),
                on_alt=high_sec and main_id != character_id,
                undisclosed=not high_sec,
            )
        )
    return events


def event_rows(events: list[Event]) -> list[dict]:
    names = _character_names(e.character_id for e in events)
    return [
        {
            "occurred_at": e.occurred_at,
            "kind": e.kind,
            "character_id": e.character_id,
            "character_name": (
                UNDISCLOSED
                if e.undisclosed
                else names.get(e.character_id, "A Minmatar Fleet pilot")
            ),
            "others": e.others,
            "action": e.action,
            "verb": e.verb,
            "subject": e.subject,
            "subject_type": e.subject_type,
            "subject_id": e.subject_id,
            "tail": e.tail,
            "detail": e.detail,
            "region": e.region,
            "amount": e.amount,
            "on_alt": e.on_alt,
            "undisclosed": e.undisclosed,
        }
        for e in events
    ]


def _events(start, end) -> list[dict]:
    """The hero's Live band: one pilot's own kill, loss, site or mining run.
    Large-fleet fights are left to the week table's Fleet activity tab."""
    events = [e for e in _combat_events(start, end) if not e.group]
    events += _site_events(start, end) + _mining_events(start, end)
    events = [e for e in events if e.character_id or e.undisclosed]
    events.sort(key=lambda e: e.occurred_at, reverse=True)
    return event_rows(events[:MAX_EVENTS])


# --------------------------------------------------------------------------
# Public entry points
# --------------------------------------------------------------------------


def build_fast(now=None) -> dict:
    now = now or timezone.now()
    return {
        "generated_at": now,
        "delay_minutes": int(DELAY.total_seconds() // 60),
        "day": _day_totals(now - timedelta(hours=24), now),
        "hourly_kills": _hourly_kills(now),
        "week": _week_totals(now - timedelta(days=7), now),
        "events": _events(now - timedelta(hours=24), now),
    }


def build_slow(now=None) -> dict:
    now = now or timezone.now()
    end = now
    return {
        "timezone_kills": _timezone_kills(end),
        "moments": _moments(end),
    }


def landing_pulse() -> dict:
    fast = FAST.get_or_compute(build_fast)
    slow = SLOW.get_or_compute(build_slow)
    freight = _freight(fast["generated_at"])
    return {
        **fast,
        **slow,
        "day": {**fast["day"], **freight["day"]},
        "week": {**fast["week"], **freight["week"]},
    }

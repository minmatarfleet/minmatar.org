"""What the war and battles endpoints return (``services/battles.py``)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone as dt_timezone

from app.paging import clamp_offset
from battlereports.models import BattleReport
from campaigns.models import (
    BattleKind,
    BattleSource,
    Campaign,
    CampaignBattle,
    CampaignSideKillmail,
    SideOutcome,
)
from campaigns.constants import BATTLE_SIZE_TIERS, battle_size
from campaigns.services import battles
from eveonline.models import EveAlliance
from eveuniverse.models import EveSolarSystem
from fleets.helpers.fights.rounds import brtools_related_url


def may_add_report(user, campaign: Campaign) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    # pylint: disable-next=import-outside-toplevel
    from campaigns.endpoints.manage import _can_edit

    return _can_edit(user, campaign, "battles")


def _alliance_names(alliance_ids: set[int], campaign: Campaign) -> dict:
    """{alliance id: (name, ticker)}: the campaign's party rows first, then
    the alliances we know."""
    names = {
        party.alliance_id: (party.name, party.ticker)
        for party in campaign.parties.filter(alliance_id__in=alliance_ids)
    }
    for alliance_id, name, ticker in EveAlliance.objects.filter(
        alliance_id__in=alliance_ids
    ).values_list("alliance_id", "name", "ticker"):
        known = names.get(alliance_id, ("", ""))
        names[alliance_id] = (known[0] or name, known[1] or ticker or "")
    return names


def _alliances(alliance_ids: list[int], names: dict) -> list[dict]:
    return [
        {
            "alliance_id": alliance_id,
            "name": names.get(alliance_id, ("", ""))[0] or str(alliance_id),
            "ticker": names.get(alliance_id, ("", ""))[1],
        }
        for alliance_id in battles.ours_first(alliance_ids)
    ]


def war(campaign: Campaign, user) -> dict:
    sides = battles.side_alliances(campaign)
    return {
        **battles.war_totals(campaign),
        "allies": [
            {"alliance_id": p.alliance_id, "name": p.name, "ticker": p.ticker}
            for p in sides["ally"]
        ],
        "enemies": [
            {"alliance_id": p.alliance_id, "name": p.name, "ticker": p.ticker}
            for p in sides["enemy"]
        ],
        "can_add_report": may_add_report(user, campaign),
    }


@dataclass(frozen=True)
class BattleFilters:
    """What the Battles tab narrows its list to; the defaults are the
    whole list of our battles, newest first."""

    kind: str = BattleKind.BATTLE
    # "ours", "third_party" or "all".
    show: str = "ours"
    # A size tier (``constants.BATTLE_SIZE_TIERS``) and those above it.
    size: str = "all"
    alliance_ids: tuple[int, ...] = ()
    system_id: int | None = None
    # An EVE (UTC) date.
    day: date | None = None
    npsi: bool = False
    report: bool = False
    multi_system: bool = False
    # "newest", "isk" (ISK we destroyed) or "pilots".
    sort: str = "newest"


SORTS = {
    "newest": ("-started_at", "-id"),
    "isk": ("-isk_ours", "-started_at", "-id"),
    "pilots": ("-pilot_count", "-started_at", "-id"),
}


def _size_floor(size: str) -> int | None:
    for tier, floor in BATTLE_SIZE_TIERS:
        if tier == size:
            return floor
    return None


def _base(campaign: Campaign, filters: BattleFilters):
    """The battles before the filters that read lists (alliances,
    systems): kind, whose, day and the stored flags."""
    found = battles.visible_battles(
        campaign, kind=filters.kind, third_party=filters.show != "ours"
    )
    if filters.show == "third_party":
        found = found.filter(third_party=True)
    if filters.day is not None:
        found = found.filter(started_at__date=filters.day)
    if filters.npsi:
        found = found.filter(npsi=True)
    if filters.report:
        found = found.filter(source=BattleSource.REPORT)
    return found


def _list_matches(battle: dict, filters: BattleFilters) -> bool:
    """The filters on a battle's alliances and systems, read in memory:
    JSON lists the database can't search on every backend."""
    systems = battle["system_ids"] or []
    if filters.alliance_ids and not set(filters.alliance_ids) & set(
        battle["ally_alliance_ids"] or []
    ):
        return False
    if filters.system_id and filters.system_id not in systems:
        return False
    if filters.multi_system and len(systems) < 2:
        return False
    floor = _size_floor(filters.size)
    if floor is not None and battle["isk_ours"] < floor:
        return False
    return True


LIGHT_FIELDS = (
    "id",
    "started_at",
    "isk_ours",
    "isk_destroyed",
    "pilot_count",
    "ally_alliance_ids",
    "system_ids",
    "third_party",
    "npsi",
    "source",
)


def filtered_battles(campaign: Campaign, filters: BattleFilters):
    """The battles matching ``filters``, in their sort order."""
    found = _base(campaign, filters)
    if (
        filters.alliance_ids
        or filters.system_id
        or filters.multi_system
        or _size_floor(filters.size) is not None
    ):
        ids = [
            battle["id"]
            for battle in found.values(*LIGHT_FIELDS)
            if _list_matches(battle, filters)
        ]
        found = found.filter(id__in=ids)
    return found.order_by(*SORTS.get(filters.sort, SORTS["newest"]))


def battle_rows(
    campaign: Campaign,
    user,
    limit: int,
    kind: str = BattleKind.BATTLE,
    third_party: bool = False,
    offset: int = 0,
    filters: BattleFilters | None = None,
) -> list[dict]:
    """A page of battles (or, with ``kind="kills"``, the smaller fights),
    newest first, ties by id so pages never overlap; third parties' too
    with ``third_party``. ``filters`` narrows and sorts the list."""
    filters = filters or BattleFilters(
        kind=kind, show="all" if third_party else "ours"
    )
    start = clamp_offset(offset)
    rows = list(filtered_battles(campaign, filters)[start : start + limit])
    return battle_rows_for(rows, campaign, user)


def _isk_day(moment) -> str:
    return moment.date().isoformat()


def battle_stats(campaign: Campaign, filters: BattleFilters) -> dict:
    """The Battles tab's header numbers, facet counts, ISK per EVE day and
    largest battles, for the battles matching ``filters``. Each facet is
    counted with every other filter applied, so its counts say what
    picking it would show."""
    everything = list(
        battles.visible_battles(
            campaign, kind=filters.kind, third_party=True
        ).values(*LIGHT_FIELDS)
    )

    def matching(**changes) -> list[dict]:
        wanted = replace(filters, **changes)
        return [battle for battle in everything if _matches(battle, wanted)]

    shown = matching()
    ours = [battle for battle in shown if not battle["third_party"]]
    largest = sorted(
        ours, key=lambda battle: (-battle["isk_ours"], battle["id"])
    )[:4]

    days: dict[str, dict] = {}
    for battle in matching(show="all", day=None):
        if battle["started_at"] is None:
            continue
        day = days.setdefault(
            _isk_day(battle["started_at"]),
            {
                "day": _isk_day(battle["started_at"]),
                "isk_ours": 0,
                "isk_third_party": 0,
                "battles": 0,
                "third_party_battles": 0,
            },
        )
        if battle["third_party"]:
            day["isk_third_party"] += battle["isk_destroyed"]
            day["third_party_battles"] += 1
        else:
            day["isk_ours"] += battle["isk_ours"]
            day["battles"] += 1

    by_show = {
        show: len(matching(show=show))
        for show in ("ours", "third_party", "all")
    }
    by_size = {
        tier: len(matching(size=tier))
        for tier in ["all", *[tier for tier, _ in BATTLE_SIZE_TIERS[1:]]]
    }
    alliance_counts: Counter = Counter()
    for battle in matching(alliance_ids=()):
        alliance_counts.update(set(battle["ally_alliance_ids"] or []))
    system_counts: Counter = Counter()
    for battle in matching(system_id=None):
        system_counts.update(set(battle["system_ids"] or []))
    flag_counts = {
        "npsi": len(matching(npsi=True)),
        "report": len(matching(report=True)),
        "multi_system": len(matching(multi_system=True)),
    }

    names = dict(
        EveSolarSystem.objects.filter(id__in=list(system_counts)).values_list(
            "id", "name"
        )
    )
    alliances = _alliance_names(set(alliance_counts), campaign)
    largest_rows = battle_rows_for(
        list(
            CampaignBattle.objects.filter(
                id__in=[battle["id"] for battle in largest]
            )
        ),
        campaign,
        None,
    )
    largest_rows.sort(key=lambda row: (-row["isk_ours"], row["id"]))
    undisclosed = [
        battle
        for battle in ours
        if battle["started_at"] and battle["started_at"] < campaign.start_at
    ]
    return {
        "battles": len(ours),
        "third_party_battles": len(shown) - len(ours),
        "undisclosed_battles": len(undisclosed),
        "undisclosed_isk_ours": sum(
            battle["isk_ours"] for battle in undisclosed
        ),
        "isk_ours": sum(battle["isk_ours"] for battle in ours),
        "isk_all": sum(battle["isk_destroyed"] for battle in shown),
        "largest": largest_rows,
        "days": sorted(days.values(), key=lambda day: day["day"]),
        "facets": {
            "show": by_show,
            "size": by_size,
            "alliances": [
                {
                    **alliance,
                    "count": alliance_counts[alliance["alliance_id"]],
                }
                for alliance in _alliances(
                    [aid for aid, _ in alliance_counts.most_common()],
                    alliances,
                )
            ],
            "systems": [
                {
                    "solar_system_id": system_id,
                    "solar_system_name": names.get(system_id, str(system_id)),
                    "count": count,
                }
                for system_id, count in sorted(
                    system_counts.items(),
                    key=lambda item: (
                        -item[1],
                        names.get(item[0], str(item[0])),
                    ),
                )
            ],
            **flag_counts,
        },
    }


def _matches(battle: dict, filters: BattleFilters) -> bool:
    """``_base`` and ``_list_matches`` on a light row, for the stats."""
    if filters.show == "ours" and battle["third_party"]:
        return False
    if filters.show == "third_party" and not battle["third_party"]:
        return False
    if filters.day is not None and (
        battle["started_at"] is None
        or battle["started_at"].date() != filters.day
    ):
        return False
    if filters.npsi and not battle["npsi"]:
        return False
    if filters.report and battle["source"] != BattleSource.REPORT:
        return False
    return _list_matches(battle, filters)


class _SystemStats:
    """One system of one battle, from its killmails."""

    def __init__(self):
        self.started_at: datetime | None = None
        self.ended_at: datetime | None = None
        self.isk = 0
        self.isk_ours = 0
        self.recorded = True
        self.alliances: Counter = Counter()

    def add(self, mail: dict) -> None:
        moment = mail["killmail_time"]
        if self.started_at is None or moment < self.started_at:
            self.started_at = moment
        if self.ended_at is None or moment > self.ended_at:
            self.ended_at = moment
        self.isk += mail["isk_value"] or 0
        if mail["outcome"] == SideOutcome.DESTROYED:
            self.isk_ours += mail["isk_value"] or 0
        self.recorded = self.recorded and mail["participants_recorded"]
        self.alliances.update(mail["ally_alliance_ids"] or [])

    def hours(self) -> list[datetime]:
        """Every hour the fighting here reached, from the one it started."""
        if self.started_at is None:
            return []
        hour = self.started_at.replace(minute=0, second=0, microsecond=0)
        found = []
        while hour <= self.ended_at:
            found.append(hour)
            hour += timedelta(hours=1)
        return found


def system_stats(rows) -> dict[tuple[int, int], _SystemStats]:
    """{(battle id, system id): its stats}, one query for the whole list.
    br.evetools' related page covers one system around one hour, so each
    system links to the hour its fighting started, and the later hours it
    reached."""
    stats: dict[tuple[int, int], _SystemStats] = defaultdict(_SystemStats)
    for mail in CampaignSideKillmail.objects.filter(
        battle_id__in=[battle.id for battle in rows]
    ).values(
        "battle_id",
        "solar_system_id",
        "killmail_time",
        "isk_value",
        "ally_alliance_ids",
        "outcome",
        "participants_recorded",
    ):
        stats[(mail["battle_id"], mail["solar_system_id"])].add(mail)
    return stats


def sides_known(battle: CampaignBattle) -> bool:
    """Every mail of the battle says who stood where."""
    mails = battle.killmails.all()
    return (
        mails.exists()
        and not mails.filter(participants_recorded=False).exists()
    )


def _sides_known(battle: CampaignBattle, stats) -> bool:
    found = [stats[key] for key in stats if key[0] == battle.id]
    return bool(found) and all(system.recorded for system in found)


def battle_systems(
    battle: CampaignBattle, names: list[str], stats, alliances
) -> list[dict]:
    """A row per system, in the order the fighting reached them: when it
    started and ended there, what died there (and what our side killed),
    which of our alliances were on its mails, and its br.evetools links,
    one per hour from the hour it started."""
    systems = []
    for system_id, name in zip(battle.system_ids or [], names):
        found = stats.get((battle.id, system_id))
        hours = (found and found.hours()) or (
            [battle.started_at.replace(minute=0, second=0, microsecond=0)]
            if battle.started_at
            else []
        )
        links = [
            {"hour": hour, "url": brtools_related_url(system_id, hour)}
            for hour in hours
        ]
        systems.append(
            {
                "solar_system_id": system_id,
                "solar_system_name": name,
                "brtools_url": links[0]["url"] if links else "",
                "links": links,
                "started_at": (found and found.started_at)
                or battle.started_at,
                "ended_at": (found and found.ended_at) or battle.ended_at,
                "isk_destroyed": found.isk if found else 0,
                "isk_ours": found.isk_ours if found else 0,
                "allies": _alliances(
                    (
                        [aid for aid, _ in found.alliances.most_common()]
                        if found
                        else []
                    ),
                    alliances,
                ),
            }
        )
    return sorted(
        systems,
        key=lambda system: system["started_at"]
        or datetime.max.replace(tzinfo=dt_timezone.utc),
    )


def battle_rows_for(rows, campaign: Campaign, user) -> list[dict]:
    """Seven queries for the whole list, whatever its length (eight when
    some of its battles have a /brs report)."""
    near = {
        battle.id: battle
        for battle in CampaignBattle.objects.filter(
            id__in={b.near_battle_id for b in rows if b.near_battle_id}
        ).only("id", "started_at", "ally_alliance_ids", "solar_system_id")
    }
    system_ids = {sid for battle in rows for sid in battle.system_ids or []}
    systems = dict(
        EveSolarSystem.objects.filter(id__in=system_ids).values_list(
            "id", "name"
        )
    )
    stats = system_stats(rows)
    alliances = _alliance_names(
        {aid for battle in rows for aid in battle.ally_alliance_ids or []}
        | {aid for found in stats.values() for aid in found.alliances}
        | {
            aid for battle in near.values() for aid in battle.ally_alliance_ids
        },
        campaign,
    )
    can_remove = may_add_report(user, campaign)
    report_ids = {b.battle_report_id for b in rows if b.battle_report_id}
    report_slugs = (
        dict(
            BattleReport.objects.filter(id__in=report_ids).values_list(
                "id", "slug"
            )
        )
        if report_ids
        else {}
    )
    return [
        _row(
            battle,
            campaign,
            systems,
            alliances,
            can_remove,
            stats,
            near,
            report_slugs,
        )
        for battle in rows
    ]


def _near(battle: CampaignBattle, near: dict, alliances) -> dict | None:
    other = near.get(battle.near_battle_id)
    if other is None:
        return None
    return {
        "id": other.id,
        "started_at": other.started_at,
        "allies": _alliances(list(other.ally_alliance_ids or []), alliances),
    }


def _row(
    battle: CampaignBattle,
    campaign: Campaign,
    systems,
    alliances,
    can_remove,
    stats,
    near,
    report_slugs,
) -> dict:
    names = [systems.get(sid, str(sid)) for sid in battle.system_ids or []]
    by_start = battle_systems(battle, names, stats, alliances)
    links = [
        {
            "solar_system_id": system["solar_system_id"],
            "solar_system_name": system["solar_system_name"],
            "url": system["brtools_url"],
        }
        for system in by_start
        if system["brtools_url"]
    ]
    return {
        "id": battle.id,
        "source": battle.source,
        "report_status": battle.report_status,
        "report_url": battle.report_url,
        "battle_report_slug": report_slugs.get(battle.battle_report_id, ""),
        "started_at": battle.started_at,
        "ended_at": battle.ended_at,
        "solar_system_id": battle.solar_system_id,
        "solar_system_name": names[0] if names else "",
        "other_system_names": names[1:],
        "killmail_count": battle.killmail_count,
        "pilot_count": battle.pilot_count,
        "isk_destroyed": battle.isk_destroyed,
        "isk_ours": battle.isk_ours,
        "size": battle_size(battle.isk_ours),
        "kind": battle.kind,
        "npsi": battle.npsi,
        "third_party": battle.third_party,
        "mixed_sides": battle.mixed_sides,
        "allied_count": battle.allied_count,
        "near_battle": _near(battle, near, alliances),
        "undisclosed_phase": bool(
            battle.started_at and battle.started_at < campaign.start_at
        ),
        "sides_known": _sides_known(battle, stats),
        "our_pilot_count": battle.our_pilot_count,
        "their_pilot_count": battle.their_pilot_count,
        "allies": _alliances(list(battle.ally_alliance_ids or []), alliances),
        "brtools_url": links[0]["url"] if links else "",
        "brtools_links": links,
        "systems": by_start,
        "can_remove": can_remove and battle.source == BattleSource.REPORT,
    }

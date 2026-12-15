"""What the war and battles endpoints return (``services/battles.py``)."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime

from campaigns.models import (
    BattleKind,
    BattleSource,
    Campaign,
    CampaignBattle,
    CampaignSideKillmail,
)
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


def battle_rows(
    campaign: Campaign,
    user,
    limit: int,
    kind: str = BattleKind.BATTLE,
    third_party: bool = False,
    offset: int = 0,
) -> list[dict]:
    """A page of battles (or, with ``kind="kills"``, the smaller fights),
    newest first, ties by id so pages never overlap; third parties' too
    with ``third_party``."""
    start = max(0, offset)
    found = battles.visible_battles(
        campaign, kind=kind, third_party=third_party
    )
    rows = list(found[start : start + limit])
    return battle_rows_for(rows, campaign, user)


class _SystemStats:
    """One system of one battle, from its killmails."""

    def __init__(self):
        self.started_at: datetime | None = None
        self.isk = 0
        self.hours: Counter = Counter()
        self.alliances: Counter = Counter()

    def add(self, mail: dict) -> None:
        moment = mail["killmail_time"]
        if self.started_at is None or moment < self.started_at:
            self.started_at = moment
        self.isk += mail["isk_value"] or 0
        self.hours[moment.replace(minute=0, second=0, microsecond=0)] += 1
        self.alliances.update(mail["ally_alliance_ids"] or [])

    def busiest_hour(self) -> datetime | None:
        """The hour with the most kills, the earlier hour on a tie."""
        if not self.hours:
            return None
        return min(self.hours, key=lambda hour: (-self.hours[hour], hour))


def system_stats(rows) -> dict[tuple[int, int], _SystemStats]:
    """{(battle id, system id): its stats}, one query for the whole list.
    br.evetools' related page covers one system around one hour, so each
    system links to its own busiest hour."""
    stats: dict[tuple[int, int], _SystemStats] = defaultdict(_SystemStats)
    for mail in CampaignSideKillmail.objects.filter(
        battle_id__in=[battle.id for battle in rows]
    ).values(
        "battle_id",
        "solar_system_id",
        "killmail_time",
        "isk_value",
        "ally_alliance_ids",
    ):
        stats[(mail["battle_id"], mail["solar_system_id"])].add(mail)
    return stats


def brtools_links(
    battle: CampaignBattle, names: list[str], stats
) -> list[dict]:
    """One br.evetools related link per system, busiest system first."""
    if not battle.started_at:
        return []
    links = []
    for system_id, name in zip(battle.system_ids or [], names):
        found = stats.get((battle.id, system_id))
        hour = (found and found.busiest_hour()) or battle.started_at
        links.append(
            {
                "solar_system_id": system_id,
                "solar_system_name": name,
                "url": brtools_related_url(system_id, hour),
            }
        )
    return links


def battle_systems(
    battle: CampaignBattle, links: list[dict], stats, alliances
) -> list[dict]:
    """A row per system: when the fighting there started, what died there,
    which of our alliances were on its mails, and its br.evetools link."""
    systems = []
    for link in links:
        found = stats.get((battle.id, link["solar_system_id"]))
        systems.append(
            {
                "solar_system_id": link["solar_system_id"],
                "solar_system_name": link["solar_system_name"],
                "brtools_url": link["url"],
                "started_at": (found and found.started_at)
                or battle.started_at,
                "isk_destroyed": found.isk if found else 0,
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
    return sorted(systems, key=lambda system: system["started_at"])


def battle_rows_for(rows, campaign: Campaign, user) -> list[dict]:
    """Six queries for the whole list, whatever its length."""
    system_ids = {sid for battle in rows for sid in battle.system_ids or []}
    systems = dict(
        EveSolarSystem.objects.filter(id__in=system_ids).values_list(
            "id", "name"
        )
    )
    stats = system_stats(rows)
    alliances = _alliance_names(
        {aid for battle in rows for aid in battle.ally_alliance_ids or []}
        | {aid for found in stats.values() for aid in found.alliances},
        campaign,
    )
    can_remove = may_add_report(user, campaign)
    return [
        _row(battle, systems, alliances, can_remove, stats) for battle in rows
    ]


def _row(
    battle: CampaignBattle, systems, alliances, can_remove, stats
) -> dict:
    names = [systems.get(sid, str(sid)) for sid in battle.system_ids or []]
    links = brtools_links(battle, names, stats)
    return {
        "id": battle.id,
        "source": battle.source,
        "report_status": battle.report_status,
        "report_url": battle.report_url,
        "started_at": battle.started_at,
        "ended_at": battle.ended_at,
        "solar_system_id": battle.solar_system_id,
        "solar_system_name": names[0] if names else "",
        "other_system_names": names[1:],
        "killmail_count": battle.killmail_count,
        "pilot_count": battle.pilot_count,
        "isk_destroyed": battle.isk_destroyed,
        "kind": battle.kind,
        "npsi": battle.npsi,
        "third_party": battle.third_party,
        "our_pilot_count": battle.our_pilot_count,
        "their_pilot_count": battle.their_pilot_count,
        "allies": _alliances(list(battle.ally_alliance_ids or []), alliances),
        "brtools_url": links[0]["url"] if links else "",
        "brtools_links": links,
        "systems": battle_systems(battle, links, stats, alliances),
        "can_remove": can_remove and battle.source == BattleSource.REPORT,
    }

"""What the war and battles endpoints return (``services/battles.py``)."""

from __future__ import annotations

from datetime import datetime, timezone as dt_timezone

from django.db.models import Count
from django.db.models.functions import TruncHour

from campaigns.models import (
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


def battle_rows(campaign: Campaign, user, limit: int) -> list[dict]:
    rows = list(battles.visible_battles(campaign)[:limit])
    return battle_rows_for(rows, campaign, user)


def busiest_hours(rows) -> dict[tuple[int, int], datetime]:
    """{(battle id, system id): the hour with the most kills there}, the
    earlier hour on a tie. br.evetools' related page covers one system
    around one hour, so each system links to its own busiest hour."""
    counted = (
        CampaignSideKillmail.objects.filter(
            battle_id__in=[battle.id for battle in rows]
        )
        .annotate(hour=TruncHour("killmail_time", tzinfo=dt_timezone.utc))
        .values("battle_id", "solar_system_id", "hour")
        .annotate(kills=Count("id"))
        .order_by("battle_id", "solar_system_id", "-kills", "hour")
    )
    best: dict[tuple[int, int], datetime] = {}
    for row in counted:
        best.setdefault(
            (row["battle_id"], row["solar_system_id"]), row["hour"]
        )
    return best


def brtools_links(
    battle: CampaignBattle, names: list[str], hours
) -> list[dict]:
    """One br.evetools related link per system, busiest system first."""
    if not battle.started_at:
        return []
    return [
        {
            "solar_system_id": system_id,
            "solar_system_name": name,
            "url": brtools_related_url(
                system_id, hours.get((battle.id, system_id), battle.started_at)
            ),
        }
        for system_id, name in zip(battle.system_ids or [], names)
    ]


def battle_rows_for(rows, campaign: Campaign, user) -> list[dict]:
    """Six queries for the whole list, whatever its length."""
    system_ids = {sid for battle in rows for sid in battle.system_ids or []}
    systems = dict(
        EveSolarSystem.objects.filter(id__in=system_ids).values_list(
            "id", "name"
        )
    )
    alliances = _alliance_names(
        {aid for battle in rows for aid in battle.ally_alliance_ids or []},
        campaign,
    )
    can_remove = may_add_report(user, campaign)
    hours = busiest_hours(rows)
    return [
        _row(battle, systems, alliances, can_remove, hours) for battle in rows
    ]


def _row(
    battle: CampaignBattle, systems, alliances, can_remove, hours
) -> dict:
    names = [systems.get(sid, str(sid)) for sid in battle.system_ids or []]
    links = brtools_links(battle, names, hours)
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
        "allies": _alliances(list(battle.ally_alliance_ids or []), alliances),
        "brtools_url": links[0]["url"] if links else "",
        "brtools_links": links,
        "can_remove": can_remove and battle.source == BattleSource.REPORT,
    }

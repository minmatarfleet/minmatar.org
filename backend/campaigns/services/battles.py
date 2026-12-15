"""Score a campaign's killfeed by side and group it into battles.

``CampaignKillmail`` only holds mails an enlisted pilot is on. This module
keeps a second, wider record beside it: every killmail in the campaign's
kill scope (``services/kill_scope.py``), scored by the side of each party on
it (``CampaignParty``: ally, enemy, third party). That is what the war's
totals and the Battles tab read, so the coalition's fights count whether or
not anyone enlisted.

- ``record_feed_killmail`` runs from the feed's ingest hook
  (``attribution.attribute_feed_killmail``) and the sweeps.
- ``rebuild_feed_battles`` groups recent mails into battles: kills in one
  constellation with no gap longer than ``BATTLE_GAP``. It runs after every
  sweep (``tasks.sweep_campaign_killmails``).
- A battle keeps only the systems an ally fought in (``ally_systems``): a
  third party's kills next door are not our battle.
- A coordinator's battle report (``services/battle_reports.py``) owns its
  mails; a rebuild never takes them back.
"""

from __future__ import annotations

from collections import Counter
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from campaigns.models import (
    BattleSource,
    Campaign,
    CampaignBattle,
    CampaignParty,
    CampaignSideKillmail,
    COUNTING_STATUSES,
    PartyKind,
    PartySide,
    SideOutcome,
)
from campaigns.services.structures import is_structure_type
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveuniverse.models import EveSolarSystem

# Two kills further apart than this are two battles.
BATTLE_GAP = timedelta(minutes=30)
# A feed battle needs this many kills, one of them ours.
BATTLE_MIN_KILLS = 3
# How far back a scheduled rebuild looks.
REBUILD_HOURS = 48


class Sides:
    """A campaign's parties, loaded once and answered in memory."""

    def __init__(self, campaign: Campaign):
        self.by_kind: dict[str, dict[int, str]] = {
            kind: {} for kind in PartyKind.values
        }
        for party in CampaignParty.objects.filter(campaign=campaign):
            entity_id = party.entity_id
            if entity_id:
                self.by_kind[party.kind][int(entity_id)] = party.side

    def side_of(self, entity: dict) -> str:
        """The most specific party match: character, corporation,
        alliance, then faction. "" when no party matches."""
        for kind, key in (
            (PartyKind.CHARACTER, "character_id"),
            (PartyKind.CORPORATION, "corporation_id"),
            (PartyKind.ALLIANCE, "alliance_id"),
            (PartyKind.FACTION, "faction_id"),
        ):
            value = entity.get(key)
            if value and int(value) in self.by_kind[kind]:
                return self.by_kind[kind][int(value)]
        return ""


def score(raw: dict, sides: Sides) -> dict:
    """The side fields for one killmail."""
    victim = raw.get("victim") or {}
    players = [a for a in raw.get("attackers") or [] if a.get("character_id")]
    victim_side = sides.side_of(victim)
    attacker_sides = [sides.side_of(attacker) for attacker in players]

    if victim_side == PartySide.ALLY:
        # Friendly fire is not a loss to the enemy.
        lost = any(side != PartySide.ALLY for side in attacker_sides)
        outcome = SideOutcome.LOST if lost else SideOutcome.OTHER
    elif PartySide.ALLY in attacker_sides:
        outcome = SideOutcome.DESTROYED
    else:
        outcome = SideOutcome.OTHER

    ally_alliances: list[int] = []
    allies = [
        a for a, s in zip(players, attacker_sides) if s == PartySide.ALLY
    ]
    if victim_side == PartySide.ALLY:
        allies.append(victim)
    for entity in allies:
        alliance_id = entity.get("alliance_id")
        if alliance_id and int(alliance_id) not in ally_alliances:
            ally_alliances.append(int(alliance_id))

    character_ids = sorted(
        {
            int(entity["character_id"])
            for entity in [victim, *players]
            if entity.get("character_id")
        }
    )
    ship_type_id = victim.get("ship_type_id")
    return {
        "victim_alliance_id": victim.get("alliance_id"),
        "victim_side": victim_side,
        "outcome": outcome,
        "ally_alliance_ids": ally_alliances,
        "character_ids": character_ids,
        "pilots": pilot_rows([victim, *players]),
        "victim_ship_type_id": int(ship_type_id) if ship_type_id else None,
        "is_structure": is_structure_type(ship_type_id),
    }


def pilot_rows(entities: list[dict]) -> list[list[int]]:
    """[character, corporation, alliance, faction] for each player, once,
    as they flew on this mail; 0 where they had none."""
    rows: dict[int, list[int]] = {}
    for entity in entities:
        character_id = entity.get("character_id")
        if not character_id or int(character_id) in rows:
            continue
        rows[int(character_id)] = [
            int(character_id),
            int(entity.get("corporation_id") or 0),
            int(entity.get("alliance_id") or 0),
            int(entity.get("faction_id") or 0),
        ]
    return [rows[key] for key in sorted(rows)]


def record_feed_killmail(
    campaign: Campaign,
    feed_killmail,
    *,
    sides: Sides | None = None,
    battle: CampaignBattle | None = None,
) -> CampaignSideKillmail:
    """Store or update one feed mail's side record for ``campaign``.

    With ``battle`` (a battle report), the mail joins that battle and counts
    even outside the campaign's scope; ``from_report`` marks a mail only the
    report brought in, so removing the report takes back just those. Without
    it, a mail keeps the battle it has.
    """
    sides = sides or Sides(campaign)
    raw = feed_killmail.raw_killmail or {}
    fields = score(raw, sides)
    fields.update(
        {
            "killmail_hash": feed_killmail.hash or "",
            "killmail_time": feed_killmail.killmail_time,
            "solar_system_id": feed_killmail.solar_system_id,
            "isk_value": int(
                (feed_killmail.zkb_meta or {}).get("totalValue") or 0
            ),
        }
    )
    if battle is not None:
        fields["battle"] = battle
        if not CampaignSideKillmail.objects.filter(
            campaign=campaign, killmail_id=feed_killmail.killmail_id
        ).exists():
            fields["from_report"] = True
    row, _ = CampaignSideKillmail.objects.update_or_create(
        campaign=campaign,
        killmail_id=feed_killmail.killmail_id,
        defaults=fields,
    )
    return row


def involves_ally(row: dict) -> bool:
    """An ally killed it or flew it: friendly fire counts as being there."""
    return (
        row["outcome"] != SideOutcome.OTHER
        or row["victim_side"] == PartySide.ALLY
    )


def ally_systems(rows) -> set[int]:
    """The systems where an ally is on at least one of ``rows``."""
    return {row["solar_system_id"] for row in rows if involves_ally(row)}


def drop_systems_without_allies(battle: CampaignBattle) -> int:
    """Take the battle's mails in systems no ally fought in off it. A mail
    only the battle's report brought in is deleted; the rest go back to
    the feed. Returns how many mails left the battle."""
    mails = battle.killmails.all()
    keep = ally_systems(
        mails.values("solar_system_id", "outcome", "victim_side")
    )
    others = mails.exclude(solar_system_id__in=keep)
    removed, _ = others.filter(from_report=True).delete()
    return removed + others.update(battle=None)


def _constellations(system_ids: set[int]) -> dict[int, int]:
    """{system id: constellation id}; a system we don't know is its own."""
    found = dict(
        EveSolarSystem.objects.filter(id__in=system_ids).values_list(
            "id", "eve_constellation_id"
        )
    )
    return {
        system_id: found.get(system_id) or -system_id
        for system_id in system_ids
    }


def _rebuild_since(campaign: Campaign, hours: int | None, since=None):
    """Where a rebuild starts: ``since``, or ``hours`` back, pulled earlier
    to the start of any feed battle still going then, so a battle is never
    cut in two."""
    if since is None and hours is None:
        return None
    if since is None:
        since = timezone.now() - timedelta(hours=hours)
    earliest = (
        CampaignBattle.objects.filter(
            campaign=campaign,
            source=BattleSource.FEED,
            ended_at__gte=since - BATTLE_GAP,
        )
        .order_by("started_at")
        .values_list("started_at", flat=True)
        .first()
    )
    return min(since, earliest) if earliest else since


def rebuild_feed_battles(
    campaign: Campaign, hours: int | None = REBUILD_HOURS, *, since=None
) -> dict:
    """Group the campaign's mails into feed battles from ``since``, or
    ``hours`` back (all of them when both are ``None``). Safe to run again:
    battles are keyed by their first killmail."""
    since = _rebuild_since(campaign, hours, since)
    mails = CampaignSideKillmail.objects.filter(campaign=campaign).filter(
        Q(battle__isnull=True) | Q(battle__source=BattleSource.FEED)
    )
    if since is not None:
        mails = mails.filter(killmail_time__gte=since)
    rows = list(
        mails.order_by("killmail_time", "killmail_id").values(
            "id",
            "killmail_id",
            "killmail_time",
            "solar_system_id",
            "outcome",
            "victim_side",
        )
    )
    constellation = _constellations({row["solar_system_id"] for row in rows})

    groups: list[list[dict]] = []
    open_group: dict[int, list[dict]] = {}
    for row in rows:
        key = constellation[row["solar_system_id"]]
        group = open_group.get(key)
        if (
            group
            and row["killmail_time"] - group[-1]["killmail_time"] <= BATTLE_GAP
        ):
            group.append(row)
            continue
        group = [row]
        open_group[key] = group
        groups.append(group)

    kept: list[CampaignBattle] = []
    battle_ids_by_row: dict[int, int | None] = {}
    for group in groups:
        systems = ally_systems(group)
        for row in group:
            battle_ids_by_row[row["id"]] = None
        group = [row for row in group if row["solar_system_id"] in systems]
        ours = any(row["outcome"] != SideOutcome.OTHER for row in group)
        if len(group) < BATTLE_MIN_KILLS or not ours:
            continue
        battle, _ = CampaignBattle.objects.get_or_create(
            campaign=campaign,
            anchor_killmail_id=group[0]["killmail_id"],
            defaults={"source": BattleSource.FEED},
        )
        kept.append(battle)
        for row in group:
            battle_ids_by_row[row["id"]] = battle.id

    by_battle: dict[int | None, list[int]] = {}
    for row_id, battle_id in battle_ids_by_row.items():
        by_battle.setdefault(battle_id, []).append(row_id)
    for battle_id, row_ids in by_battle.items():
        CampaignSideKillmail.objects.filter(id__in=row_ids).update(
            battle_id=battle_id
        )

    stale = CampaignBattle.objects.filter(
        campaign=campaign, source=BattleSource.FEED
    ).exclude(id__in=[battle.id for battle in kept])
    if since is not None:
        stale = stale.filter(started_at__gte=since)
    removed = stale.count()
    stale.delete()

    for battle in kept:
        refresh_battle(battle)
    return {"battles": len(kept), "removed": removed, "killmails": len(rows)}


def refresh_battle(battle: CampaignBattle) -> CampaignBattle:
    """Recompute a battle's numbers from its killmails."""
    mails = list(
        battle.killmails.values(
            "killmail_time",
            "solar_system_id",
            "isk_value",
            "ally_alliance_ids",
            "character_ids",
        )
    )
    if not mails:
        battle.killmail_count = 0
        battle.save(update_fields=["killmail_count", "updated_at"])
        return battle

    isk_by_system: Counter = Counter()
    alliances: Counter = Counter()
    pilots: set[int] = set()
    for mail in mails:
        isk_by_system[mail["solar_system_id"]] += mail["isk_value"]
        alliances.update(mail["ally_alliance_ids"] or [])
        pilots.update(mail["character_ids"] or [])
    systems = [system_id for system_id, _ in isk_by_system.most_common()]

    battle.started_at = min(mail["killmail_time"] for mail in mails)
    battle.ended_at = max(mail["killmail_time"] for mail in mails)
    battle.solar_system_id = systems[0]
    battle.system_ids = systems
    battle.killmail_count = len(mails)
    battle.pilot_count = len(pilots)
    battle.isk_destroyed = sum(isk_by_system.values())
    battle.ally_alliance_ids = [
        alliance_id for alliance_id, _ in alliances.most_common()
    ]
    battle.save()
    return battle


def rebuild_counting_campaigns(hours: int = REBUILD_HOURS) -> dict:
    """Rebuild every counting campaign's recent feed battles."""
    result = {}
    for campaign in Campaign.objects.filter(status__in=COUNTING_STATUSES):
        result[campaign.slug] = rebuild_feed_battles(campaign, hours=hours)
    return result


def ours_first(alliance_ids: list[int]) -> list[int]:
    """Our alliance leads on our own website; the rest keep their order."""
    return sorted(
        alliance_ids,
        key=lambda alliance_id: alliance_id != MINMATAR_FLEET_ALLIANCE_ID,
    )


def visible_battles(campaign: Campaign):
    """Feed battles, and report battles in any state, newest first.

    A report still importing has no start yet; it sorts first.
    """
    return (
        CampaignBattle.objects.filter(campaign=campaign)
        .filter(Q(source=BattleSource.REPORT) | Q(killmail_count__gt=0))
        .order_by("-started_at", "-id")
    )


def war_totals(campaign: Campaign) -> dict:
    """ISK destroyed and lost by the ally side, and the battles."""
    rows = {
        row["outcome"]: row
        for row in CampaignSideKillmail.objects.filter(campaign=campaign)
        .exclude(outcome=SideOutcome.OTHER)
        .values("outcome")
        .annotate(isk=Sum("isk_value"), count=Count("id"))
    }
    destroyed = rows.get(SideOutcome.DESTROYED, {})
    lost = rows.get(SideOutcome.LOST, {})
    isk_destroyed = int(destroyed.get("isk") or 0)
    isk_lost = int(lost.get("isk") or 0)
    total = isk_destroyed + isk_lost
    return {
        "isk_destroyed": isk_destroyed,
        "isk_lost": isk_lost,
        "kills": int(destroyed.get("count") or 0),
        "losses": int(lost.get("count") or 0),
        "efficiency": round(100 * isk_destroyed / total) if total else None,
        "battles": visible_battles(campaign)
        .filter(killmail_count__gt=0)
        .count(),
    }


def side_alliances(campaign: Campaign) -> dict[str, list[CampaignParty]]:
    """The ally and enemy alliances, most involved first; ours leads."""
    parties = list(
        CampaignParty.objects.filter(
            campaign=campaign,
            kind=PartyKind.ALLIANCE,
            side__in=[PartySide.ALLY, PartySide.ENEMY],
        )
    )
    # Battles carry their ally alliances, so this reads a few rows rather
    # than every killmail of the war.
    weight: Counter = Counter()
    for ids in CampaignBattle.objects.filter(campaign=campaign).values_list(
        "ally_alliance_ids", flat=True
    ):
        weight.update(ids or [])
    weight.update(
        dict(
            CampaignSideKillmail.objects.filter(
                campaign=campaign, victim_alliance_id__isnull=False
            )
            .values_list("victim_alliance_id")
            .annotate(n=Count("id"))
        )
    )

    def order(party: CampaignParty):
        return (
            party.alliance_id != MINMATAR_FLEET_ALLIANCE_ID,
            -weight.get(party.alliance_id, 0),
            party.name,
        )

    return {
        side: sorted([p for p in parties if p.side == side], key=order)
        for side in (PartySide.ALLY, PartySide.ENEMY)
    }

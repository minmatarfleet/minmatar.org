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
- A fight is a battle only with ``BATTLE_MIN_SIDE`` pilots on each side
  (``split_sides``); a smaller one of ours is listed as kills. Our side
  can be an NPSI fleet with a few allies in it (``CampaignBattle.npsi``).
- A third party's battle in the campaign's scope (no ally on any of its
  mails) is listed too, marked ``third_party``, and never counted toward
  the war.
- Each mail keeps who stood where (``participants``), so a rebuild after
  the feed purged its raw mail still finds the sides.
- A coordinator's battle report (``services/battle_reports.py``) owns its
  mails; a rebuild never takes them back.
"""

from __future__ import annotations

import logging
import time
from collections import Counter
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from campaigns.models import (
    BattleKind,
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
from eveonline import esi_budget
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveuniverse.models import EveSolarSystem

logger = logging.getLogger(__name__)

# Two kills further apart than this are two battles.
BATTLE_GAP = timedelta(minutes=30)
# A battle needs this many pilots on each side; anything smaller is kills.
BATTLE_MIN_SIDE = 5
# Mails recorded before their participants were: a battle needs this many.
BATTLE_MIN_KILLS = 3
# Between ESI killmail reads in a backfill: 80 a minute, 2,400 of the
# ``killmail`` group's 3,600 tokens per 15 minutes (a read costs 2), so the
# live pollers and battle reports keep a third of it.
ESI_BACKFILL_SLEEP = 0.75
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


def participants(raw: dict, sides: Sides) -> dict:
    """Who stood where on one killmail: its victim, its player attackers
    and which of them are allies."""
    victim = raw.get("victim") or {}
    players = [a for a in raw.get("attackers") or [] if a.get("character_id")]
    allies = [
        int(entity["character_id"])
        for entity in [victim, *players]
        if entity.get("character_id")
        and sides.side_of(entity) == PartySide.ALLY
    ]
    return {
        "victim_character_id": (
            int(victim["character_id"]) if victim.get("character_id") else None
        ),
        "attacker_character_ids": sorted(
            {int(attacker["character_id"]) for attacker in players}
        ),
        "ally_character_ids": sorted(set(allies)),
        "participants_recorded": True,
    }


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
        **participants(raw, sides),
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


class _Camps:
    """Union-find over pilots: each camp is pilots known to fly together,
    with the camps each one has fought."""

    def __init__(self):
        self.parent: dict[int, int] = {}
        self.enemies: dict[int, set[int]] = {}
        self.size: dict[int, int] = {}

    def find(self, pilot: int) -> int:
        parent = self.parent
        if pilot not in parent:
            parent[pilot] = pilot
            self.size[pilot] = 1
        while parent[pilot] != pilot:
            parent[pilot] = parent[parent[pilot]]
            pilot = parent[pilot]
        return pilot

    def oppose(self, first: int, second: int) -> None:
        first, second = self.find(first), self.find(second)
        if first != second:
            self.enemies.setdefault(first, set()).add(second)
            self.enemies.setdefault(second, set()).add(first)

    def _merge(self, keep: int, gone: int) -> None:
        self.parent[gone] = keep
        self.size[keep] += self.size.pop(gone)
        for enemy in self.enemies.pop(gone, set()):
            self.enemies[enemy].discard(gone)
            self.enemies[enemy].add(keep)
            self.enemies.setdefault(keep, set()).add(enemy)

    def join(self, pilots, unless_opposed: bool = False) -> None:
        """Put ``pilots`` in one camp, around the biggest camp among them.
        With ``unless_opposed``, a pilot whose camp has fought that camp
        stays where it is."""
        pilots = list(pilots)
        if not pilots:
            return
        anchor = max(
            pilots, key=lambda pilot: (self.size[self.find(pilot)], -pilot)
        )
        for pilot in pilots:
            keep, gone = self.find(anchor), self.find(pilot)
            if keep == gone:
                continue
            if unless_opposed and gone in self.enemies.get(keep, ()):
                continue
            self._merge(keep, gone)


def _against(mails, camps: _Camps) -> dict[int, set[int]]:
    """{camp: the camps that shot it or that it shot}."""
    against: dict[int, set[int]] = {}
    for mail in mails:
        victim = mail.get("victim_character_id")
        if not victim:
            continue
        for attacker in mail.get("attacker_character_ids") or []:
            first, second = camps.find(victim), camps.find(attacker)
            if first != second:
                against.setdefault(first, set()).add(second)
                against.setdefault(second, set()).add(first)
    return against


def _colour(start: int, against: dict[int, set[int]]) -> dict[int, int]:
    """Camps reachable from ``start``: 0 on its side, 1 on the other."""
    colour = {start: 0}
    queue = [start]
    while queue:
        camp = queue.pop()
        for other in against.get(camp, ()):
            if other not in colour:
                colour[other] = 1 - colour[camp]
                queue.append(other)
    return colour


def split_sides(mails) -> tuple[set[int], set[int], set[int]]:
    """The two sides of a fight, from who shot whom.

    Pilots on one mail's attacker list fly together, the campaign's allies
    fly together, and a victim is on the other side from its attackers.
    Returns (our side, their side, the allies on our side). Our side holds
    the allies; with none (a third party's fight), it is the bigger side.
    Pilots never linked to that fight (a lone kill next door) count for
    neither side; in a three-way fight the third camp joins whichever side
    it met first. A pilot on attacker lists of both sides (a third party
    shooting everyone) joins only one of them, so the two sides never merge.
    Mails without ``participants_recorded`` are skipped.
    """
    mails = [mail for mail in mails if mail.get("participants_recorded")]
    camps = _Camps()
    allies: set[int] = set()
    for mail in mails:
        allies.update(mail.get("ally_character_ids") or [])
    # Allies first, so friendly fire between them doesn't split our side.
    camps.join(sorted(allies))
    for mail in mails:
        victim = mail.get("victim_character_id")
        for attacker in mail.get("attacker_character_ids") or []:
            camps.find(attacker)
            if victim:
                camps.oppose(victim, attacker)
        if victim:
            camps.find(victim)
    for mail in mails:
        camps.join(
            mail.get("attacker_character_ids") or [], unless_opposed=True
        )
    against = _against(mails, camps)

    if allies:
        start = camps.find(min(allies))
    elif against:
        size = Counter(camps.find(pilot) for pilot in camps.parent)
        start = max(against, key=lambda camp: (size[camp], -camp))
    else:
        return set(), set(), set()

    colour = _colour(start, against)
    ours = {p for p in camps.parent if colour.get(camps.find(p)) == 0}
    theirs = {p for p in camps.parent if colour.get(camps.find(p)) == 1}
    if not allies and len(theirs) > len(ours):
        ours, theirs = theirs, ours
    return ours, theirs, allies & ours


def is_battle(ours: set, theirs: set) -> bool:
    return len(ours) >= BATTLE_MIN_SIDE and len(theirs) >= BATTLE_MIN_SIDE


SIDE_FIELDS = (
    "victim_character_id",
    "attacker_character_ids",
    "ally_character_ids",
    "participants_recorded",
)


def backfill_participants(
    campaign: Campaign,
    fetch_esi=None,
    *,
    batch_size: int = 500,
    esi_sleep_seconds: float = ESI_BACKFILL_SLEEP,
) -> dict:
    """Record who stood where on the campaign's older mails: from the feed
    while it still holds the raw mail, else from ESI by hash when
    ``fetch_esi`` is given (``feed.helpers.zkill_client.fetch_esi_killmail``).
    A mail neither has stays unrecorded and counts as "missing"; running it
    again retries those.

    ESI reads are paced (``esi_sleep_seconds`` apart) and spend the shared
    ``killmail`` budget; once ``esi_budget`` says it has no room (bucket
    reserve, error budget, or a 420/429 pause) the rest of the run reads
    the feed only, so a long history never runs the group dry.
    """
    # pylint: disable-next=import-outside-toplevel
    from feed.models import FeedKillmail

    sides = Sides(campaign)
    pending = list(
        CampaignSideKillmail.objects.filter(
            campaign=campaign, participants_recorded=False
        )
        .order_by("id")
        .values_list("id", "killmail_id", "killmail_hash")
    )
    result = {"feed": 0, "esi": 0, "missing": 0}
    esi_calls = 0
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        raws = dict(
            FeedKillmail.objects.filter(
                killmail_id__in=[killmail_id for _, killmail_id, _ in batch]
            ).values_list("killmail_id", "raw_killmail")
        )
        for row_id, killmail_id, killmail_hash in batch:
            raw = raws.get(killmail_id)
            source = "feed"
            if not raw and fetch_esi and killmail_hash:
                if not esi_budget.can_spend("killmail"):
                    logger.warning(
                        "ESI killmail budget spent: %s backfills from the "
                        "feed only for the rest of this run",
                        campaign.slug,
                    )
                    fetch_esi = None
            if not raw and fetch_esi and killmail_hash:
                source = "esi"
                if esi_calls:
                    time.sleep(esi_sleep_seconds)
                esi_calls += 1
                esi_budget.spend("killmail")
                try:
                    raw = fetch_esi(killmail_id, killmail_hash)
                except Exception:  # pylint: disable=broad-exception-caught
                    logger.warning(
                        "No ESI killmail %s for campaign %s",
                        killmail_id,
                        campaign.slug,
                        exc_info=True,
                    )
                    raw = None
            if not raw:
                result["missing"] += 1
                continue
            CampaignSideKillmail.objects.filter(id=row_id).update(
                **participants(raw, sides)
            )
            result[source] += 1
    return result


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
            *SIDE_FIELDS,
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
    battle_ids_by_row: dict[int, int | None] = {
        row["id"]: None for row in rows
    }
    for group in _engagements(groups):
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


def _engagements(groups: list[list[dict]]) -> list[list[dict]]:
    """The mails of each group worth a row: ours, in the systems an ally
    fought in, at any size; and a third party's, elsewhere, only when it
    is a battle."""
    found = []
    for group in groups:
        systems = ally_systems(group)
        ours = [row for row in group if row["solar_system_id"] in systems]
        rest = [row for row in group if row["solar_system_id"] not in systems]
        if any(row["outcome"] != SideOutcome.OTHER for row in ours):
            found.append(ours)
        if rest and is_battle(*split_sides(rest)[:2]):
            found.append(rest)
    return found


def classify(battle: CampaignBattle, mails: list[dict]) -> None:
    """Set a battle's sides, kind, NPSI and third-party flags."""
    ours, theirs, allies = split_sides(mails)
    # One unrecorded mail (recorded before the sides were, and not yet
    # backfilled) leaves the sides short: judge by the old rule instead.
    recorded = all(mail.get("participants_recorded") for mail in mails)
    battle.our_pilot_count = len(ours)
    battle.their_pilot_count = len(theirs)
    is_report = battle.source == BattleSource.REPORT
    battle.third_party = not is_report and not any(
        involves_ally(mail) for mail in mails
    )
    if is_report:
        big = True
    elif recorded:
        big = is_battle(ours, theirs)
    else:
        big = len(mails) >= BATTLE_MIN_KILLS
    battle.kind = BattleKind.BATTLE if big else BattleKind.KILLS
    battle.npsi = (
        big
        and not battle.third_party
        and bool(ours)
        and len(allies) * 2 < len(ours)
    )


def refresh_battle(battle: CampaignBattle) -> CampaignBattle:
    """Recompute a battle's numbers from its killmails."""
    mails = list(
        battle.killmails.values(
            "killmail_time",
            "solar_system_id",
            "isk_value",
            "ally_alliance_ids",
            "character_ids",
            "outcome",
            "victim_side",
            *SIDE_FIELDS,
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
    classify(battle, mails)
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


def visible_battles(
    campaign: Campaign,
    kind: str = BattleKind.BATTLE,
    third_party: bool = False,
):
    """Feed battles (or kills), and report battles in any state, newest
    first. Third parties' battles only with ``third_party``.

    A report still importing has no start yet; it sorts first.
    """
    found = (
        CampaignBattle.objects.filter(campaign=campaign, kind=kind)
        .filter(Q(source=BattleSource.REPORT) | Q(killmail_count__gt=0))
        .order_by("-started_at", "-id")
    )
    return found if third_party else found.filter(third_party=False)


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

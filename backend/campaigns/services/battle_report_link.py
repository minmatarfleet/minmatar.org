"""A campaign battle's /brs report: made from the battle's own systems and
time the first time a pilot opens it, with its sides named from the
campaign's parties once the killmails are in.

Sides, in order (empty ones left out):

1. Minmatar Fleet: FL33T and BUILD (Associates) pilots.
2. Allies: the campaign's other ally alliances.
3. On an NPSI battle, the groups that fought with us: "<biggest> (NPSI)".
4. The enemy: the campaign's enemy alliances, named after the biggest one
   ("<biggest> bloc" when there are several).
5. Every other group is a third party, never ours or theirs. They keep the
   report's automatic split among themselves, one side per cluster, named
   "<biggest> (third party)".

The sides are saved on the report like a creator's, so staff with
``battlereports.manage`` can still rename them or move a group.
"""

from __future__ import annotations

from collections import Counter
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from battlereports.models import (
    BattleReport,
    BattleReportStatus,
    BattleReportVisibility,
)
from battlereports.services import sources as report_source_rules
from battlereports.services.report import MAX_SIDE_NAME, side_teams
from campaigns.services.battles import BATTLE_GAP
from campaigns.services.disclosure import GENERIC_NAME
from campaigns.models import (
    Campaign,
    CampaignBattle,
    CampaignParty,
    PartyKind,
    PartySide,
)
from eveonline.constants import (
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from fleets.helpers.fights.battle import (
    ALLIANCE,
    CHARACTER,
    CORPORATION,
    group_of,
)

OURS = frozenset(
    {MINMATAR_FLEET_ALLIANCE_ID, MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID}
)
# The report's limits on a fight (battlereports/services/sources.py).
MAX_SYSTEMS = 5
MAX_WINDOW = timedelta(hours=6)
MAX_SYSTEM_WINDOWS = 10
# Mails a minute or two either side of the battle's first and last.
PADDING = timedelta(minutes=2)
# Campaign reports building at once, across every pilot: they have no
# creator, so the /brs per-pilot cap doesn't hold them, and each build can
# spend a large share of the shared killmail ESI budget.
MAX_BUILDING = 5

MINMATAR_FLEET = "Minmatar Fleet"
ALLIES = "Allies"
NPSI = "{name} (NPSI)"
ENEMY_ONE = "{name}"
ENEMY_MANY = "{name} bloc"
THIRD_PARTY = "{name} (third party)"


def report_sources(battle: CampaignBattle) -> dict:
    """The battle's systems (busiest first) and time as report fights: one
    fight per six hours, within the report's system caps, checked by the
    /brs rules (``SourceError`` past 90 days or for an unknown system)."""
    systems = list(dict.fromkeys(battle.system_ids or []))[:MAX_SYSTEMS]
    if not systems and battle.solar_system_id:
        systems = [battle.solar_system_id]
    start = battle.started_at - PADDING
    end = min(battle.ended_at + PADDING, timezone.now())
    fights = []
    while start < end and (len(fights) + 1) * len(systems) <= (
        MAX_SYSTEM_WINDOWS
    ):
        stop = min(start + MAX_WINDOW, end)
        fights.append({"systems": systems, "start": start, "end": stop})
        start = stop
    return report_source_rules.clean(fights=fights)


def build_problem(battle: CampaignBattle) -> str:
    """Why no report can be made for this battle yet, or ""."""
    if not (
        battle.started_at
        and battle.ended_at
        and (battle.system_ids or battle.solar_system_id)
    ):
        return "This battle has no systems or time yet."
    # A battle still being fought is regrouped every sweep: its report
    # would miss the rest of the fight.
    if battle.ended_at > timezone.now() - BATTLE_GAP:
        return "This battle is still going: its report opens 30 minutes after the last kill."
    try:
        report_sources(battle)
    except report_source_rules.SourceError as error:
        return str(error)
    return ""


def building_count() -> int:
    """Campaign reports building now; a stalled build doesn't count."""
    return BattleReport.objects.filter(
        campaign_battles__isnull=False,
        status=BattleReportStatus.PENDING,
        updated_at__gte=timezone.now() - BattleReport.BUILD_EXPIRES,
    ).count()


def open_report(battle: CampaignBattle) -> tuple[BattleReport, bool]:
    """(the battle's report, whether it was made now). A new report is
    queued to build; the caller checked the pilot may create one."""
    # pylint: disable-next=import-outside-toplevel
    from battlereports.tasks import build_battle_report

    with transaction.atomic():
        locked = CampaignBattle.objects.select_for_update().get(id=battle.id)
        if locked.battle_report_id:
            report = BattleReport.objects.filter(
                id=locked.battle_report_id
            ).first()
            if report is not None:
                return report, False
        report = BattleReport.objects.create(
            title=_title(locked),
            visibility=(
                BattleReportVisibility.MEMBERS
                if locked.campaign.undisclosed
                else BattleReportVisibility.PUBLIC
            ),
            created_by=None,
            sources=report_sources(locked),
            status=BattleReportStatus.PENDING,
        )
        locked.battle_report = report
        locked.save(update_fields=["battle_report", "updated_at"])
        transaction.on_commit(lambda: build_battle_report.delay(report.id))
    return report, True


def _title(battle: CampaignBattle) -> str:
    # pylint: disable-next=import-outside-toplevel
    from eveuniverse.models import EveSolarSystem

    name = (
        EveSolarSystem.objects.filter(id=battle.solar_system_id)
        .values_list("name", flat=True)
        .first()
    )
    # The report's title is for everyone who may open the report.
    title = (
        GENERIC_NAME if battle.campaign.undisclosed else battle.campaign.name
    )
    return f"{title} · {name}"[:120] if name else title[:120]


def retitle_reports(campaign: Campaign) -> None:
    """Match the reports' titles to the campaign's disclosure after it
    changed. Undisclosed: every one of them, a title staff wrote included.
    Disclosed: only those still under the generic title."""
    battles = CampaignBattle.objects.filter(
        campaign=campaign, battle_report__isnull=False
    ).select_related("campaign")
    if not campaign.undisclosed:
        battles = battles.filter(battle_report__title__startswith=GENERIC_NAME)
    for battle in battles:
        BattleReport.objects.filter(id=battle.battle_report_id).update(
            title=_title(battle)
        )


def _pilots_by_group(rows: list[dict]) -> Counter:
    """{group: distinct pilots} over every victim and attacker."""
    seen: dict[int, int] = {}
    for row in rows:
        victim = row["victim"]
        if victim["character"]:
            seen[victim["character"]] = group_of(
                victim["corporation"], victim["alliance"]
            )
        for attacker in row["attackers"]:
            if attacker[CHARACTER]:
                seen[attacker[CHARACTER]] = group_of(
                    attacker[CORPORATION], attacker[ALLIANCE]
                )
    return Counter(group for group in seen.values() if group)


def _party_ids(campaign_id: int, side: str) -> set[int]:
    return set(
        CampaignParty.objects.filter(
            campaign_id=campaign_id,
            kind=PartyKind.ALLIANCE,
            side=side,
            alliance_id__isnull=False,
        ).values_list("alliance_id", flat=True)
    )


def campaign_sides(
    rows: list[dict], names: dict, battle: CampaignBattle
) -> list[dict]:
    """The report's saved sides for this battle (module docstring)."""
    allies = _party_ids(battle.campaign_id, PartySide.ALLY) - OURS
    enemies = _party_ids(battle.campaign_id, PartySide.ENEMY)
    pilots = _pilots_by_group(rows)
    auto, _, _ = side_teams(rows, None)
    group_names = names.get("groups") or {}

    def biggest(groups: list[int]) -> str:
        top = max(groups, key=lambda g: (pilots[g], -g))
        return group_names.get(str(top)) or str(top)

    ours, allied, npsi, theirs = [], [], [], []
    clusters: dict[int, list[int]] = {}
    for group in sorted(pilots, key=lambda g: (-pilots[g], g)):
        if group in OURS:
            ours.append(group)
        elif group in allies:
            allied.append(group)
        elif group in enemies:
            theirs.append(group)
        elif battle.npsi and auto.get(group) == 0:
            npsi.append(group)
        else:
            clusters.setdefault(auto.get(group, -1), []).append(group)

    sides = []
    if ours:
        sides.append({"name": MINMATAR_FLEET, "groups": ours})
    if allied:
        sides.append({"name": ALLIES, "groups": allied})
    if npsi:
        sides.append({"name": NPSI.format(name=biggest(npsi)), "groups": npsi})
    if theirs:
        name = (ENEMY_ONE if len(theirs) == 1 else ENEMY_MANY).format(
            name=biggest(theirs)
        )
        sides.append({"name": name, "groups": theirs})
    for groups in sorted(
        clusters.values(), key=lambda gs: -sum(pilots[g] for g in gs)
    ):
        sides.append(
            {
                "name": THIRD_PARTY.format(name=biggest(groups)),
                "groups": groups,
            }
        )
    return [
        {**side, "name": side["name"][:MAX_SIDE_NAME]} for side in sides[:12]
    ]


def name_sides(report: BattleReport) -> bool:
    """After a build: give a campaign battle's report the campaign's sides,
    unless someone already saved sides on it. True when it saved them."""
    if report.sides or report.status != BattleReportStatus.READY:
        return False
    battle = (
        CampaignBattle.objects.filter(battle_report=report)
        .select_related("campaign")
        .first()
    )
    if battle is None or not report.killmails:
        return False
    report.sides = campaign_sides(report.killmails, report.names, battle)
    report.save(update_fields=["sides", "updated_at"])
    return True

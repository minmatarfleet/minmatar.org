"""Seed the battles the Battles tab redesign is reviewed against.

Development only. Adds six battles to a local campaign (run
`seed_campaign_dev` first), each covering a case the tab draws differently:

- a three-way battle (Mixed sides);
- a report from before the campaign's start (Undisclosed phase);
- a report whose killmails have no pilots yet (Sides unknown);
- a third party's battle overlapping ours (Not us, "next to our fight");
- a battle in a Catch system, when the dev database knows Catch;
- a battle that stays in one system for three hours (BR ≈ chooser).

Its killmails use ids from SEED_KILLMAIL_BASE, so `--reset` removes only
what this command added. `rebuild_campaign_battles` recounts report
battles from their killmails' pilots; run this again after it.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from campaigns.models import (
    BattleKind,
    BattleReportStatus,
    BattleSource,
    Campaign,
    CampaignBattle,
    CampaignSideKillmail,
    CampaignSystem,
    SideOutcome,
)
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveuniverse.models import EveSolarSystem

SEED_KILLMAIL_BASE = 9_900_000_000
FALLBACK_SYSTEMS = [30003069, 30003068]
REPORT_URL = "https://br.evetools.org/br/seeded-battle-{}"


class Command(BaseCommand):
    help = (
        "Add the Battles tab's review battles to a local campaign (dev only)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--slug", default="bleak-lands-push")
        parser.add_argument("--reset", action="store_true")
        parser.add_argument(
            "--allow-non-debug",
            action="store_true",
            help="Run without DEBUG (the e2e stack). Never on production.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["allow_non_debug"]:
            raise CommandError(
                "Development only: needs DEBUG (or --allow-non-debug)"
            )
        campaign = Campaign.objects.filter(slug=options["slug"]).first()
        if campaign is None:
            raise CommandError(
                f"No campaign {options['slug']!r}: run seed_campaign_dev first"
            )
        with transaction.atomic():
            removed = self._reset(campaign)
            if options["reset"]:
                self.stdout.write(f"Removed {removed} seeded battles")
            self._killmail_id = SEED_KILLMAIL_BASE
            seeded = self._seed(campaign)
        self.stdout.write(
            self.style.SUCCESS(f"Seeded {seeded} battles in {campaign.name}")
        )
        self.stdout.write(f"Open /campaigns/{campaign.slug}/#battles")

    def _reset(self, campaign: Campaign) -> int:
        mails = CampaignSideKillmail.objects.filter(
            campaign=campaign, killmail_id__gte=SEED_KILLMAIL_BASE
        )
        battle_ids = set(mails.values_list("battle_id", flat=True))
        mails.delete()
        removed, _ = CampaignBattle.objects.filter(id__in=battle_ids).delete()
        return removed

    def _seed(self, campaign: Campaign) -> int:
        systems = list(
            CampaignSystem.objects.filter(campaign=campaign)
            .order_by("id")
            .values_list("solar_system_id", flat=True)
        )
        # A campaign without systems (the e2e one) fights in Kamela and Kourmonen.
        systems += [s for s in FALLBACK_SYSTEMS if s not in systems]
        home, away = systems[0], systems[1]
        allies = self._allies(campaign)
        now = timezone.now()
        evening = (now - timedelta(days=1)).replace(
            hour=18, minute=17, second=0, microsecond=0
        )

        ours = self._battle(
            campaign,
            evening,
            [
                (home, 0, 143),
                (home, 62, 120),
                (home, 125, 140),
                (away, 50, 80),
            ],
            isk=71_400_000_000,
            isk_ours=52_300_000_000,
            our_pilots=62,
            their_pilots=167,
            allies=allies,
        )
        self._battle(
            campaign,
            evening + timedelta(minutes=45),
            [(away, 0, 28)],
            isk=2_400_000_000,
            isk_ours=0,
            our_pilots=0,
            their_pilots=31,
            allies=[],
            third_party=True,
            near_battle=ours,
        )
        self._battle(
            campaign,
            evening - timedelta(hours=4),
            [(away, 0, 38)],
            isk=6_200_000_000,
            isk_ours=3_900_000_000,
            our_pilots=51,
            their_pilots=45,
            allies=allies,
            mixed_sides=True,
        )
        self._battle(
            campaign,
            evening - timedelta(days=1, hours=-3),
            [(home, 0, 50)],
            isk=14_800_000_000,
            isk_ours=9_100_000_000,
            our_pilots=0,
            their_pilots=0,
            pilot_count=140,
            allies=[],
            report=True,
            recorded=False,
        )
        self._battle(
            campaign,
            campaign.start_at - timedelta(days=2, hours=3),
            [(home, 0, 35)],
            isk=4_100_000_000,
            isk_ours=2_700_000_000,
            our_pilots=28,
            their_pilots=33,
            allies=allies,
            report=True,
        )
        seeded = 5
        catch = self._catch_system()
        if catch:
            self._battle(
                campaign,
                evening - timedelta(days=2),
                [(catch, 0, 22)],
                isk=1_300_000_000,
                isk_ours=1_100_000_000,
                our_pilots=24,
                their_pilots=9,
                allies=allies,
            )
            seeded += 1
        else:
            self.stdout.write(
                "No Catch system in this database: skipped that one"
            )
        return seeded

    def _battle(
        self,
        campaign: Campaign,
        started_at: datetime,
        stretches: list[tuple[int, int, int]],
        *,
        isk: int,
        isk_ours: int,
        our_pilots: int,
        their_pilots: int,
        allies: list[int],
        pilot_count: int | None = None,
        third_party: bool = False,
        mixed_sides: bool = False,
        near_battle: CampaignBattle | None = None,
        report: bool = False,
        recorded: bool = True,
    ) -> CampaignBattle:
        """A battle over `stretches` of (system, first minute, last minute),
        two killmails a stretch: one we destroyed, one we lost."""
        times = [
            started_at + timedelta(minutes=minute)
            for _, first, last in stretches
            for minute in (first, last)
        ]
        system_ids = list(dict.fromkeys(system for system, _, _ in stretches))
        battle = CampaignBattle.objects.create(
            campaign=campaign,
            source=BattleSource.REPORT if report else BattleSource.FEED,
            report_url=REPORT_URL.format(self._killmail_id) if report else "",
            report_status=(BattleReportStatus.IMPORTED if report else ""),
            started_at=min(times),
            ended_at=max(times),
            solar_system_id=system_ids[0],
            system_ids=system_ids,
            killmail_count=len(times),
            pilot_count=(
                pilot_count
                if pilot_count is not None
                else our_pilots + their_pilots
            ),
            isk_destroyed=isk,
            isk_ours=isk_ours,
            ally_alliance_ids=allies,
            kind=BattleKind.BATTLE,
            our_pilot_count=our_pilots,
            their_pilot_count=their_pilots,
            allied_count=0,
            third_party=third_party,
            mixed_sides=mixed_sides,
            near_battle=near_battle,
        )
        share = len(stretches) * 2
        lost = (isk - isk_ours) // share
        destroyed = isk_ours // len(stretches) if not third_party else 0
        for system, first, last in stretches:
            for minute, outcome, value in (
                (
                    first,
                    (
                        SideOutcome.OTHER
                        if third_party
                        else SideOutcome.DESTROYED
                    ),
                    destroyed if not third_party else isk // share,
                ),
                (
                    last,
                    SideOutcome.OTHER if third_party else SideOutcome.LOST,
                    lost if not third_party else isk // share,
                ),
            ):
                self._killmail_id += 1
                CampaignSideKillmail.objects.create(
                    campaign=campaign,
                    battle=battle,
                    killmail_id=self._killmail_id,
                    killmail_time=started_at + timedelta(minutes=minute),
                    solar_system_id=system,
                    isk_value=value,
                    outcome=outcome,
                    ally_alliance_ids=allies,
                    participants_recorded=recorded,
                    from_report=report,
                )
        return battle

    def _allies(self, campaign: Campaign) -> list[int]:
        """Our alliance and the allies the campaign's mails already name."""
        seen = [MINMATAR_FLEET_ALLIANCE_ID]
        for ids in (
            CampaignSideKillmail.objects.filter(campaign=campaign)
            .exclude(killmail_id__gte=SEED_KILLMAIL_BASE)
            .values_list("ally_alliance_ids", flat=True)[:500]
        ):
            for alliance_id in ids or []:
                if alliance_id not in seen:
                    seen.append(alliance_id)
        return seen[:3]

    def _catch_system(self) -> int | None:
        found = (
            EveSolarSystem.objects.filter(
                eve_constellation__eve_region__name="Catch"
            )
            .values_list("id", flat=True)
            .first()
        )
        return found

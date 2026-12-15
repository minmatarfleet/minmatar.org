"""Score a campaign's feed killmails by side and regroup its battles.

The sweeps cover the last 48 hours. Run this once for a campaign that
started earlier, or after changing its parties; the feed keeps 30 days.

    python manage.py rebuild_campaign_battles second-providence-war --hours 720

After the sweep it records who stood where on mails stored before that was
kept (``battles.backfill_participants``: the feed while it still has the
raw mail, else ESI by killmail hash; ``--no-esi`` skips ESI), then regroups
every battle, so old fights are classed by the current rules (battle,
kills, NPSI, third party). To reclassify every campaign's history at once:

    python manage.py rebuild_campaign_battles --all

``--all`` covers the counting campaigns and every other campaign that has
side killmails (a finished war); only counting campaigns are swept.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from campaigns.models import COUNTING_STATUSES, Campaign, CampaignSideKillmail
from campaigns.services import attribution, battles
from feed.helpers.zkill_client import fetch_esi_killmail


class Command(BaseCommand):
    help = "Score a campaign's feed killmails by side and rebuild its battles"

    def add_arguments(self, parser):
        parser.add_argument("slug", nargs="?")
        parser.add_argument("--hours", type=int, default=720)
        parser.add_argument(
            "--all",
            action="store_true",
            help="Every counting campaign and every campaign with side "
            "killmails",
        )
        parser.add_argument(
            "--no-esi",
            action="store_true",
            help="Backfill participants from the feed only",
        )

    def handle(self, *args, **options):
        if options["all"] == bool(options["slug"]):
            raise CommandError("Give a campaign slug or --all")
        if options["all"]:
            with_mails = CampaignSideKillmail.objects.values("campaign_id")
            campaigns = list(
                Campaign.objects.filter(
                    Q(status__in=COUNTING_STATUSES) | Q(id__in=with_mails)
                ).order_by("id")
            )
        else:
            campaign = Campaign.objects.filter(slug=options["slug"]).first()
            if campaign is None:
                raise CommandError(f"No campaign {options['slug']}")
            campaigns = [campaign]

        fetch_esi = None if options["no_esi"] else fetch_esi_killmail
        for campaign in campaigns:
            swept = None
            if not options["all"] or campaign.status in COUNTING_STATUSES:
                swept = attribution.sweep_campaign(
                    campaign, hours=options["hours"]
                )
            backfilled = battles.backfill_participants(
                campaign, fetch_esi=fetch_esi
            )
            rebuilt = battles.rebuild_feed_battles(campaign, hours=None)
            # Reports keep their mails through a rebuild: recount their
            # sides from the participants just backfilled.
            battles.refresh_report_battles(campaign)
            self.stdout.write(
                f"{campaign.slug}: swept={swept} "
                f"backfilled={backfilled} battles={rebuilt}"
            )

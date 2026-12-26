"""Count a campaign again from its first day, for every pilot who counts now.

The sweeps only look back two days. Run this once after who counts has
changed (pilots used to enlist first), so the kills, sites and fleets of the
whole campaign are there. Safe to run twice: everything is keyed or
recomputed, and what was counted for a pilot who has since left stays.

    python manage.py recount_campaign second-providence-war
"""

from __future__ import annotations

import math
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from campaigns.helpers import campaign_clock, campaign_day
from campaigns.models import COUNTING_STATUSES, Campaign
from campaigns.services import attribution, fleets, stats
from campaigns.services.kill_scope import kill_scope_system_ids
from campaigns.tasks import (
    attribute_new_payouts,
    ingest_synced_killmails,
)


class Command(BaseCommand):
    help = "Count a running campaign's kills, sites and fleets again."

    def add_arguments(self, parser):
        parser.add_argument("slug")

    def handle(self, *args, **options):
        campaign = Campaign.objects.filter(slug=options["slug"]).first()
        if campaign is None:
            raise CommandError(f"No campaign {options['slug']}.")
        if campaign.status not in COUNTING_STATUSES:
            raise CommandError(
                f"{campaign.slug} is {campaign.status}: only a campaign that "
                "is still counting can be recounted."
            )
        before = stats.campaign_totals(campaign)

        since_start = timezone.now() - campaign.start_at
        hours = max(1, math.ceil(since_start / timedelta(hours=1)))
        ingest_synced_killmails(
            kill_scope_system_ids(campaign), campaign.start_at
        )
        swept = attribution.sweep_campaign(campaign, hours=hours)
        attribute_new_payouts(hours=hours)

        first = campaign_day(campaign.start_at)
        last = campaign_day(campaign_clock(campaign))
        days = [first + timedelta(n) for n in range((last - first).days + 1)]
        for day in days:
            fleets.link_killmails_to_fleets(campaign, day)
        stats.materialise_days(campaign, days)
        stats.rebuild_stats(campaign)

        after = stats.campaign_totals(campaign)
        self.stdout.write(
            f"{campaign.slug}: {swept['attributed']} mails added; "
            + "; ".join(
                f"{key} {before[key]} -> {after[key]}"
                for key in ("pilots", "kills", "losses")
            )
        )

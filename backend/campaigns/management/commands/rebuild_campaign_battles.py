"""Score a campaign's feed killmails by side and regroup its battles.

The sweeps cover the last 48 hours. Run this once for a campaign that
started earlier, or after changing its parties; the feed keeps 30 days.

    python manage.py rebuild_campaign_battles second-providence-war --hours 720
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from campaigns.models import Campaign
from campaigns.services import attribution, battles


class Command(BaseCommand):
    help = "Score a campaign's feed killmails by side and rebuild its battles"

    def add_arguments(self, parser):
        parser.add_argument("slug")
        parser.add_argument("--hours", type=int, default=720)

    def handle(self, *args, **options):
        campaign = Campaign.objects.filter(slug=options["slug"]).first()
        if campaign is None:
            raise CommandError(f"No campaign {options['slug']}")
        swept = attribution.sweep_campaign(campaign, hours=options["hours"])
        rebuilt = battles.rebuild_feed_battles(campaign, hours=None)
        self.stdout.write(f"swept={swept} battles={rebuilt}")

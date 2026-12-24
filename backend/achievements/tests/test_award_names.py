"""Awards given before the rename take the new names."""

import importlib

from django.apps import apps
from django.contrib.auth.models import User
from django.test import TestCase

from campaigns.models import CampaignAward
from campaigns.tests.helpers import make_campaign


class RenameTests(TestCase):
    def test_old_awards_are_renamed(self):
        campaign = make_campaign()
        user = User.objects.create(username="u")
        for code in ("warlord", "closer", "ever_present"):
            CampaignAward.objects.create(
                campaign=campaign,
                user=user,
                code=code,
                label=code,
                scope="campaign",
            )
        migration = importlib.import_module(
            "campaigns.migrations.0056_rename_campaign_awards"
        )
        migration.rename(apps, None)
        self.assertEqual(
            dict(CampaignAward.objects.values_list("code", "label")),
            {
                "top_scorer": "Top Scorer",
                "plexer": "Plexer",
                "ever_present": "ever_present",
            },
        )

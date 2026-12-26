"""The dev seeds put the pilots who fought in a campaign in the Alliance."""

from django.contrib.auth.models import User
from django.db.models import signals
from django.test import TestCase

import factory

from campaigns.helpers import CampaignPilots
from campaigns.management.seed_pilots import seed_pilots
from campaigns.tests.helpers import (
    make_campaign,
    make_feed_killmail,
    make_pilot,
)
from eveonline.models import EveCharacter
from groups.helpers.feature_access import clear_feature_cache


class SeedPilotsTests(TestCase):
    def setUp(self):
        self.campaign = make_campaign()
        self.member, _ = make_pilot("member", 9601)
        self.outsider = User.objects.create(username="outsider")
        EveCharacter.objects.create(
            character_id=9602, character_name="Outsider", user=self.outsider
        )

    def test_pilots_on_the_systems_kills_start_counting(self):
        make_feed_killmail(
            961, victim_character_id=9999, attacker_ids=[9601, 9602]
        )
        self.assertIsNone(CampaignPilots().user_for(9602))

        # Muted: joining the Alliance also syncs Discord roles.
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            seeded = seed_pilots(self.campaign, limit=5, days=7)
        clear_feature_cache()

        self.assertEqual(seeded, [self.member.id, self.outsider.id])
        self.assertEqual(CampaignPilots().user_for(9602), self.outsider.id)

    def test_nobody_on_a_kill_seeds_nobody(self):
        self.assertEqual(seed_pilots(self.campaign, limit=5, days=7), [])

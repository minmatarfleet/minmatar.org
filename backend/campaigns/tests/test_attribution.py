"""Attribution is the one thing that must never lose a kill."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from campaigns.models import (
    CampaignKillmail,
    CampaignKind,
    CampaignStatus,
    CampaignStructure,
    KillmailOutcome,
    StructureSource,
    StructureStatus,
    SystemGoal,
)
from campaigns.services.attribution import (
    attribute_feed_killmail,
    sweep_recent,
)
from eveonline.models import EveCharacter
from campaigns.tests.helpers import (
    make_pilot,
    make_campaign,
    make_feed_killmail,
)

AMAMAKE = 30002537


class AttributionTests(TestCase):
    def setUp(self):
        self.campaign = make_campaign()
        self.user, self.character = make_pilot("pilot", 1001)

    def test_kill_by_our_pilot_is_a_kill(self):
        feed_killmail = make_feed_killmail(
            1, victim_character_id=9999, attacker_ids=[1001]
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 1)

        mail = CampaignKillmail.objects.get(campaign=self.campaign)
        self.assertEqual(mail.outcome, KillmailOutcome.KILL)
        self.assertEqual(mail.enlisted_attacker_count, 1)
        self.assertEqual(mail.participants.count(), 1)

    def test_loss_of_our_pilot_is_a_loss(self):
        feed_killmail = make_feed_killmail(
            2, victim_character_id=1001, attacker_ids=[9999]
        )
        attribute_feed_killmail(feed_killmail)

        mail = CampaignKillmail.objects.get(campaign=self.campaign)
        self.assertEqual(mail.outcome, KillmailOutcome.LOSS)

    def test_our_pilots_on_both_sides_is_an_awox(self):
        make_pilot("traitor", 1002)
        feed_killmail = make_feed_killmail(
            3, victim_character_id=1001, attacker_ids=[1002]
        )
        attribute_feed_killmail(feed_killmail)

        mail = CampaignKillmail.objects.get(campaign=self.campaign)
        self.assertEqual(mail.outcome, KillmailOutcome.AWOX)

    def test_mail_with_nobody_of_ours_is_ignored(self):
        feed_killmail = make_feed_killmail(
            4, victim_character_id=8888, attacker_ids=[9999]
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 0)
        self.assertEqual(CampaignKillmail.objects.count(), 0)

    def test_mail_outside_the_campaign_systems_is_ignored(self):
        feed_killmail = make_feed_killmail(
            5,
            solar_system_id=AMAMAKE,
            victim_character_id=9999,
            attacker_ids=[1001],
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 0)

    def test_a_pilot_outside_the_alliance_does_not_count(self):
        user = User.objects.create(username="militia")
        EveCharacter.objects.create(
            character_id=1003, character_name="Militia", user=user
        )
        feed_killmail = make_feed_killmail(
            6, victim_character_id=9999, attacker_ids=[1003]
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 0)
        self.assertEqual(attribute_feed_killmail(feed_killmail, rosters={}), 0)

    def test_every_character_of_an_alliance_pilot_counts(self):
        """Nobody signs up: a new character counts from its first kill."""
        EveCharacter.objects.create(
            character_id=1004, character_name="Alt", user=self.user
        )
        for killmail_id, rosters in ((7, None), (71, {})):
            feed_killmail = make_feed_killmail(
                killmail_id, victim_character_id=9999, attacker_ids=[1004]
            )
            self.assertEqual(
                attribute_feed_killmail(feed_killmail, rosters=rosters), 1
            )

    def test_draft_campaigns_do_not_attribute(self):
        self.campaign.status = CampaignStatus.DRAFT
        self.campaign.save()
        feed_killmail = make_feed_killmail(
            8, victim_character_id=9999, attacker_ids=[1001]
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 0)

    def test_scheduled_campaigns_attribute_so_nothing_is_missed(self):
        """A campaign is created before it starts; the hook is already live."""
        self.campaign.status = CampaignStatus.SCHEDULED
        self.campaign.save()
        feed_killmail = make_feed_killmail(
            9, victim_character_id=9999, attacker_ids=[1001]
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 1)

    def test_attribution_is_idempotent_and_records_every_source(self):
        feed_killmail = make_feed_killmail(
            10, victim_character_id=9999, attacker_ids=[1001]
        )
        attribute_feed_killmail(feed_killmail, source="stream")
        attribute_feed_killmail(feed_killmail, source="sweep")

        self.assertEqual(CampaignKillmail.objects.count(), 1)
        mail = CampaignKillmail.objects.get()
        self.assertEqual(mail.first_seen_via, "stream")
        self.assertCountEqual(mail.sources, ["stream", "sweep"])

    def test_a_later_stream_sighting_marks_the_mail_on_zkillboard(self):
        feed_killmail = make_feed_killmail(
            12, victim_character_id=9999, attacker_ids=[1001]
        )
        attribute_feed_killmail(feed_killmail, source="esi")
        mail = CampaignKillmail.objects.get()
        self.assertFalse(mail.on_zkillboard)
        self.assertEqual(mail.first_seen_via, "esi")

        attribute_feed_killmail(feed_killmail, source="stream")
        mail.refresh_from_db()
        self.assertTrue(mail.on_zkillboard)
        self.assertEqual(mail.first_seen_via, "esi")
        self.assertCountEqual(mail.sources, ["esi", "stream"])

    def test_sweep_recovers_a_mail_the_stream_never_attributed(self):
        make_feed_killmail(11, victim_character_id=9999, attacker_ids=[1001])
        self.assertEqual(CampaignKillmail.objects.count(), 0)

        result = sweep_recent(hours=48)
        self.assertEqual(result["attributed"], 1)
        self.assertEqual(CampaignKillmail.objects.count(), 1)


class OpsTheaterAttributionTests(TestCase):
    """Ops theaters do not score ship kills unless a structure is on grid."""

    def setUp(self):
        self.campaign = make_campaign(
            kind=CampaignKind.STRATEGIC,
            slug="ops-attr",
            short_code="OPA",
            destruction_enabled=False,
        )
        self.system = self.campaign.systems.first()
        self.system.is_fw_objective = False
        self.system.goal = SystemGoal.NONE
        self.system.save(update_fields=["is_fw_objective", "goal"])
        self.user, self.character = make_pilot("scout", 2001)

    def test_ship_kill_in_ops_theater_without_structure_is_ignored(self):
        feed_killmail = make_feed_killmail(
            101, victim_character_id=9999, attacker_ids=[2001]
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 0)
        self.assertEqual(CampaignKillmail.objects.count(), 0)

    def test_ship_kill_in_ops_theater_with_structure_is_attributed(self):
        CampaignStructure.objects.create(
            campaign=self.campaign,
            name="Enemy Fort",
            structure_type="fortizar",
            solar_system_id=self.system.solar_system_id,
            system_name=self.system.name,
            status=StructureStatus.ANCHORED,
            source=StructureSource.RECON,
        )
        feed_killmail = make_feed_killmail(
            102, victim_character_id=9999, attacker_ids=[2001]
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 1)
        self.assertEqual(CampaignKillmail.objects.count(), 1)

    def test_fw_objective_still_attributes_ship_kills(self):
        self.system.is_fw_objective = True
        self.system.goal = SystemGoal.TAKE
        self.system.save(update_fields=["is_fw_objective", "goal"])
        feed_killmail = make_feed_killmail(
            103, victim_character_id=9999, attacker_ids=[2001]
        )
        self.assertEqual(attribute_feed_killmail(feed_killmail), 1)

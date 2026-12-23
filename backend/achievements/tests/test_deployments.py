"""Who fought in a deployment, and on how many days."""

from datetime import datetime, timedelta
from datetime import timezone as datetime_timezone
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from achievements.helpers import deployments, refresh
from achievements.models import DeploymentTotals, PilotDeployment
from achievements.tests.helpers import (
    AMAMAKE,
    HOSTILE_ALLIANCE,
    MUNINN,
    make_fleet,
    make_kill,
    make_pilot,
)
from campaigns.services import awards
from campaigns.models import CampaignAward, CampaignParticipantStat
from campaigns.tests.helpers import KAMELA, make_campaign

SIEGE = next(
    row
    for row in deployments.WRITTEN_DEPLOYMENTS
    if row.code == "siege-of-auga"
)


def july(day: int, hour: int = 19) -> datetime:
    return datetime(2026, 7, day, hour, tzinfo=datetime_timezone.utc)


class DaysFoughtTests(TestCase):
    def setUp(self):
        self.user, (self.main, self.alt) = make_pilot("Bran", "Bran Alt")

    def part(self, user=None):
        ranked, _ = deployments.deployment_parts(SIEGE)
        return dict(ranked).get((user or self.user).id)

    def test_a_kill_a_loss_and_a_fleet_each_make_a_day(self):
        make_kill(july(13), self.main)
        make_kill(july(14), victim=self.main)
        fc, _ = make_pilot("Fc")
        make_fleet(july(15), fc, (self.main, MUNINN))
        part = self.part()
        self.assertEqual(len(part.days), 3)
        self.assertEqual(len(part.kills), 1)
        self.assertEqual(len(part.fleets), 1)

    def test_a_pilots_characters_count_as_one(self):
        make_kill(july(13), self.main, self.alt)
        make_kill(july(13, 21), self.alt)
        part = self.part()
        self.assertEqual(len(part.days), 1)
        self.assertEqual(len(part.kills), 2)

    def test_a_day_rolls_over_at_eleven(self):
        make_kill(july(13, 23), self.main)
        make_kill(july(14, 10), self.main)
        make_kill(july(14, 11), self.main)
        self.assertEqual(len(self.part().days), 2)

    def test_outside_the_area_or_the_dates_counts_for_nothing(self):
        make_kill(july(13), self.main, system=AMAMAKE)
        make_kill(july(11), self.main)
        make_kill(july(19), self.main)
        self.assertIsNone(self.part())

    def test_flying_for_someone_else_counts_for_nothing(self):
        make_kill(july(13), self.main, alliance=HOSTILE_ALLIANCE)
        self.assertIsNone(self.part())

    def test_a_fleet_that_was_somewhere_else_counts_for_nothing(self):
        make_fleet(july(13), self.user, (self.main, MUNINN), system=AMAMAKE)
        self.assertIsNone(self.part())

    def test_a_cancelled_fleet_counts_for_nothing(self):
        make_fleet(
            july(13), self.user, (self.main, MUNINN), status="cancelled"
        )
        self.assertIsNone(self.part())


class RefreshTests(TestCase):
    def test_pilots_are_ranked_and_rewritten(self):
        first, (one,) = make_pilot("One")
        second, (two,) = make_pilot("Two")
        for day in (13, 14):
            make_kill(july(day), one)
        make_kill(july(13), two)
        for _ in range(2):
            refresh.refresh_deployments()
        rows = PilotDeployment.objects.filter(deployment="siege-of-auga")
        self.assertEqual(
            list(rows.order_by("rank").values_list("user_id", "days")),
            [(first.id, 2), (second.id, 1)],
        )
        totals = DeploymentTotals.objects.get(deployment="siege-of-auga")
        self.assertEqual(totals.pilots, 2)

    def test_an_area_that_cant_be_read_keeps_the_stamps(self):
        user, (main,) = make_pilot("One")
        make_kill(july(13), main)
        refresh.refresh_deployments()
        with patch.object(
            deployments.Deployment, "system_ids", return_value=set()
        ):
            refresh.refresh_deployments()
        self.assertTrue(PilotDeployment.objects.filter(user=user).exists())


class CampaignDeploymentTests(TestCase):
    def setUp(self):
        self.campaign = make_campaign(slug="second-providence-war")
        self.user, (self.main,) = make_pilot("One")
        make_kill(timezone.now() - timedelta(days=1), self.main, system=KAMELA)

    def codes(self):
        return [row.code for row in deployments.all_deployments()]

    def test_a_campaign_brings_its_own_area_and_dates(self):
        refresh.refresh_deployments()
        row = PilotDeployment.objects.get(user=self.user)
        self.assertEqual(row.deployment, "providence-2nd-war")

    def test_an_undisclosed_campaign_has_no_stamp(self):
        refresh.refresh_deployments()
        self.campaign.undisclosed = True
        self.campaign.save()
        self.assertNotIn("providence-2nd-war", self.codes())
        refresh.refresh_deployments()
        self.assertFalse(PilotDeployment.objects.exists())

    def test_a_campaign_with_no_art_has_no_stamp(self):
        self.campaign.slug = "something-new"
        self.campaign.save()
        self.assertEqual(
            self.codes(),
            [
                "siege-of-auga",
                "etherium-reach",
                "scalding-pass",
                "providence-1st-war",
            ],
        )

    def end_campaign(self, hours_ago):
        self.campaign.status = "completed"
        self.campaign.end_at = timezone.now() - timedelta(hours=hours_ago)
        self.campaign.start_at = self.campaign.end_at - timedelta(days=20)
        self.campaign.save()

    def test_ever_present_goes_to_the_pilot_with_the_most_days(self):
        plexer, _ = make_pilot("Plexer")
        CampaignParticipantStat.objects.create(
            campaign=self.campaign, user=plexer, active_days=6, points=1
        )
        self.end_campaign(hours_ago=25)
        make_kill(
            self.campaign.end_at - timedelta(days=2), self.main, system=KAMELA
        )
        self.assertEqual(awards.award_ever_present(), 1)
        award = CampaignAward.objects.get(code="ever_present")
        self.assertEqual(award.user, self.user)
        self.assertEqual(award.payload["value"], 1)
        self.assertEqual(awards.award_ever_present(), 0)

    def test_ever_present_waits_a_day_for_late_killmails(self):
        self.end_campaign(hours_ago=23)
        make_kill(
            self.campaign.end_at - timedelta(days=2), self.main, system=KAMELA
        )
        awards.close_campaign(self.campaign)
        self.assertEqual(awards.award_ever_present(), 0)
        self.assertFalse(CampaignAward.objects.exists())

    def test_ever_present_waits_for_an_area_it_can_read(self):
        CampaignParticipantStat.objects.create(
            campaign=self.campaign, user=self.user, active_days=6, points=1
        )
        self.end_campaign(hours_ago=25)
        with patch.object(
            deployments.Deployment, "system_ids", return_value=set()
        ):
            self.assertEqual(awards.award_ever_present(), 0)
        self.assertEqual(awards.award_ever_present(), 1)

    def test_days_in_a_retired_system_still_count(self):
        make_kill(timezone.now() - timedelta(days=1), self.main, system=KAMELA)
        self.campaign.systems.update(retired_at=timezone.now())
        refresh.refresh_deployments()
        self.assertTrue(
            PilotDeployment.objects.filter(
                user=self.user, deployment="providence-2nd-war"
            ).exists()
        )

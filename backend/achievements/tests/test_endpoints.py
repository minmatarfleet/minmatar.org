"""What a pilot's page shows, and who may open it."""

from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from achievements.helpers.refresh import refresh_deployments
from achievements.models import PilotDeployment, PilotRoleCount, WeeklyTop
from achievements.tests.helpers import allow_viewing, make_kill, make_pilot
from campaigns.models import CampaignAward
from campaigns.tests.helpers import KAMELA, auth_headers, make_campaign
from tribes.models import Tribe, TribeGroup, TribeGroupChief

BASE = "/api/achievements"


class AchievementsApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user, (self.main, self.alt) = make_pilot("Bran", "Bran Alt")
        viewer, _ = make_pilot("Viewer")
        self.viewer = allow_viewing(viewer)
        self.outsider, _ = make_pilot("Outsider")

    def get(self, path, user):
        return self.client.get(f"{BASE}{path}", **auth_headers(user))

    def seed_deployment(self):
        self.campaign = make_campaign(
            slug="second-providence-war", name="Second Providence War"
        )
        make_kill(timezone.now() - timedelta(days=1), self.main, system=KAMELA)
        refresh_deployments()

    def test_signed_out_is_refused(self):
        self.assertEqual(self.client.get(f"{BASE}/me").status_code, 401)

    def test_your_own_page_needs_no_right(self):
        self.assertEqual(self.get("/me", self.outsider).status_code, 200)

    def test_a_pilot_without_a_main_still_has_a_page(self):
        user = User.objects.create(username="nobody")
        body = self.get("/me", user).json()
        self.assertIsNone(body["character_id"])
        self.assertEqual(body["deployments"], [])

    def test_members_open_a_page_by_the_main_only(self):
        self.seed_deployment()
        path = f"/pilots/{self.main.character_id}"
        body = self.get(path, self.viewer).json()
        self.assertEqual(body["character_name"], "Bran")
        self.assertNotIn("Bran Alt", str(body))
        self.assertNotIn("handle-bran", str(body))
        self.assertEqual(self.get(path, self.outsider).status_code, 403)
        alt = self.get(f"/pilots/{self.alt.character_id}", self.viewer)
        nobody = self.get("/pilots/1", self.viewer)
        self.assertEqual(alt.status_code, 404)
        self.assertEqual(alt.json(), nobody.json())

    def test_a_login_that_never_flew_with_us_has_no_page(self):
        outsider = self.outsider.eveplayer.primary_character.character_id
        path = f"/pilots/{outsider}"
        self.assertEqual(self.get(path, self.viewer).status_code, 404)
        PilotDeployment.objects.create(
            user=self.outsider, deployment="scalding-pass", days=1, rank=1
        )
        self.assertEqual(self.get(path, self.viewer).status_code, 200)

    def test_since_is_only_for_our_pilots(self):
        self.assertIsNone(self.get("/me", self.outsider).json()["since"])
        with patch(
            "achievements.helpers.profile.is_community_member",
            return_value=True,
        ):
            self.assertIsNotNone(
                self.get("/me", self.outsider).json()["since"]
            )

    def test_every_kind_of_stamp(self):
        self.seed_deployment()
        PilotRoleCount.objects.create(user=self.user, role="logi", fleets=26)
        for week in (3, 10):
            WeeklyTop.objects.create(
                code="solo",
                week_start=date(2026, 12, week),
                user=self.user,
                value=4,
            )
        CampaignAward.objects.create(
            campaign=self.campaign,
            user=self.user,
            code="plexer",
            label="Plexer",
            scope="campaign",
        )
        body = self.get("/me", self.user).json()
        self.assertEqual(
            body["deployments"],
            [
                {
                    "code": "providence-2nd-war",
                    "name": "Second Providence War",
                    "days": 1,
                    "rank": 1,
                    "pilots": 1,
                }
            ],
        )
        self.assertEqual(
            body["roles"], [{"role": "logi", "fleets": 26, "paper": "silver"}]
        )
        self.assertEqual(body["weekly_tops"], [{"code": "solo", "wins": 2}])
        self.assertEqual(body["awards"][0]["code"], "plexer")
        self.assertEqual(
            body["current_deployment"]["code"], "providence-2nd-war"
        )

    def test_positions_are_the_tribe_then_its_groups(self):
        tribe = Tribe.objects.create(
            name="Pulse", slug="pulse", chief=self.user
        )
        group = TribeGroup.objects.create(tribe=tribe, name="Technology")
        TribeGroupChief.objects.create(tribe_group=group, user=self.user)
        body = self.get("/me", self.user).json()
        self.assertEqual(
            [(row["kind"], row["name"]) for row in body["positions"]],
            [("tribe_chief", "Pulse"), ("group_chief", "Technology")],
        )

    def test_a_deployment_opened(self):
        self.seed_deployment()
        path = (
            f"/pilots/{self.main.character_id}/deployments/providence-2nd-war"
        )
        body = self.get(path, self.viewer).json()
        self.assertEqual((body["days"], body["kills"]), (1, 1))
        self.assertEqual(body["total_days"], 8)
        self.assertEqual(body["path"], "/campaigns/second-providence-war/")
        self.assertEqual(body["top"][0]["character_name"], "Bran")
        self.assertEqual(self.get(path, self.outsider).status_code, 403)

    def test_someone_who_left_sees_their_part_but_no_other_names(self):
        self.seed_deployment()
        path = (
            f"/pilots/{self.main.character_id}/deployments/providence-2nd-war"
        )
        body = self.get(path, self.user).json()
        self.assertEqual(body["days"], 1)
        self.assertEqual(body["top"], [])

    def test_hiding_a_campaign_hides_its_stamp_at_once(self):
        self.seed_deployment()
        self.campaign.undisclosed = True
        self.campaign.save()
        self.assertTrue(PilotDeployment.objects.exists())
        body = self.get("/me", self.user).json()
        self.assertEqual(body["deployments"], [])
        self.assertIsNone(body["current_deployment"])
        path = f"/pilots/{self.main.character_id}/deployments/"
        opened = self.get(path + "providence-2nd-war", self.user)
        self.assertEqual(opened.status_code, 404)

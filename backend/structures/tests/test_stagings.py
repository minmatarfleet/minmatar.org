from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.test import Client

from app.test import TestCase
from eveonline.models import EveLocation
from groups.helpers.feature_access import clear_feature_cache

URL = "/api/structures/locations/stagings"


def make_location(location_id, name, short_name, **flags):
    flags.setdefault("audience", EveLocation.AUDIENCE_PUBLIC)
    return EveLocation.objects.create(
        location_id=location_id,
        location_name=name,
        solar_system_id=30000000 + location_id,
        solar_system_name=f"System {short_name}",
        short_name=short_name,
        **flags,
    )


class StagingsEndpointTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.client = Client()
        self.home = make_location(
            1, "Home Station - Example", "Home", staging_active=True
        )

    def test_no_deployment_lists_only_home(self):
        body = self.client.get(URL).json()
        self.assertEqual(body["home"]["short_name"], "Home")
        self.assertEqual(body["deployments"], [])

    def test_lists_deployments_but_not_other_locations(self):
        make_location(2, "Forward Station", "Forward", deployment_active=True)
        make_location(3, "Elsewhere Station", "Elsewhere")
        body = self.client.get(URL).json()
        self.assertEqual(
            [row["short_name"] for row in body["deployments"]], ["Forward"]
        )
        self.assertEqual(
            body["deployments"][0]["solar_system_name"], "System Forward"
        )

    def test_no_staging_gives_null_home(self):
        self.home.delete()
        cache.clear()
        self.assertIsNone(self.client.get(URL).json()["home"])

    def test_alliance_only_deployment_hidden_from_signed_out(self):
        make_location(
            2,
            "Forward Station",
            "Forward",
            deployment_active=True,
            audience=EveLocation.AUDIENCE_ALLIANCE,
        )
        self.home.audience = EveLocation.AUDIENCE_PUBLIC
        self.home.save()
        cache.clear()
        anonymous = self.client.get(URL).json()
        self.assertEqual(anonymous["deployments"], [])
        self.assertEqual(anonymous["home"]["short_name"], "Home")

        self.user.user_permissions.add(
            Permission.objects.get(
                codename="view_evestructure",
                content_type__app_label="structures",
            )
        )
        clear_feature_cache()
        member = self.client.get(
            URL, HTTP_AUTHORIZATION=f"Bearer {self.token}"
        ).json()
        self.assertEqual(len(member["deployments"]), 1)


class CampaignDeploymentTestCase(TestCase):
    """A deployment linked to a campaign: the campaign shows to everyone,
    the station only to alliance members and the campaign's members."""

    def setUp(self):
        super().setUp()
        cache.clear()
        clear_feature_cache()
        self.client = Client()
        # pylint: disable=import-outside-toplevel
        from campaigns.tests.helpers import make_campaign

        self.campaign = make_campaign()
        self.forward = make_location(
            2,
            "Forward Station",
            "Forward",
            deployment_active=True,
            deployment_campaign=self.campaign,
        )

    def _get(self, token=None):
        cache.clear()
        headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
        return self.client.get(URL, **headers).json()

    def test_signed_out_sees_campaign_without_station(self):
        body = self._get()
        self.assertEqual(body["deployments"], [])
        self.assertEqual(len(body["campaigns"]), 1)
        self.assertEqual(body["campaigns"][0]["slug"], "test-push")
        self.assertEqual(body["campaigns"][0]["name"], "Test Push")
        self.assertEqual(body["campaigns"][0]["locations"], [])

    def test_signed_in_outsider_sees_campaign_without_station(self):
        body = self._get(self.token)
        self.assertEqual(body["deployments"], [])
        self.assertEqual(body["campaigns"][0]["locations"], [])

    def test_alliance_member_sees_station(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename="view_evestructure",
                content_type__app_label="structures",
            )
        )
        clear_feature_cache()
        body = self._get(self.token)
        self.assertEqual(
            [row["short_name"] for row in body["deployments"]], ["Forward"]
        )
        self.assertEqual(
            [row["location_id"] for row in body["campaigns"][0]["locations"]],
            [2],
        )

    def test_enlisted_outsider_sees_station(self):
        # pylint: disable=import-outside-toplevel
        from campaigns.models import CampaignEnlistment

        CampaignEnlistment.objects.create(
            campaign=self.campaign, user=self.user, status="active"
        )
        body = self._get(self.token)
        self.assertEqual(
            [row["short_name"] for row in body["campaigns"][0]["locations"]],
            ["Forward"],
        )

    def test_finished_campaign_is_not_listed(self):
        # pylint: disable=import-outside-toplevel
        from campaigns.models import CampaignStatus

        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save()
        body = self._get()
        self.assertEqual(body["campaigns"], [])
        self.assertEqual(body["deployments"], [])

    def test_undisclosed_campaign_is_not_listed(self):
        self.campaign.undisclosed = True
        self.campaign.save()
        self.assertEqual(self._get()["campaigns"], [])

    def test_station_type_from_location(self):
        self.forward.type_id = 35834
        self.forward.save()
        self.user.user_permissions.add(
            Permission.objects.get(
                codename="view_evestructure",
                content_type__app_label="structures",
            )
        )
        clear_feature_cache()
        body = self._get(self.token)
        self.assertEqual(body["deployments"][0]["type_id"], 35834)

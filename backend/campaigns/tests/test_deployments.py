"""Home and Deployment theaters: a campaign's deployment systems in the
feed, and capital and Amarr fleet alerts routed to Home, the campaign's
coordination intel channel, or both."""

from __future__ import annotations

from datetime import datetime, timezone as dt_tz
from unittest.mock import MagicMock, patch

from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.utils import timezone

from campaigns import tasks
from campaigns.models import (
    AreaScope,
    CampaignArea,
    CampaignStatus,
    CampaignStructure,
)
from campaigns.services import deployments
from campaigns.tests.helpers import KAMELA, make_campaign
from campaigns.tests.helpers import make_link
from feed.constants import (
    AMAMAKE_SOLAR_SYSTEM_ID,
    FACTION_AMARR,
    METERS_PER_LIGHT_YEAR,
)
from feed.helpers.amarr_fleet_pings import maybe_notify_amarr_fleet
from feed.helpers.capital_pings import maybe_notify_capital_kill
from feed.helpers.system_distance import light_years_between_systems
from feed.models import (
    FeedAmarrFleetAlert,
    FeedAmarrFleetPing,
    FeedCapitalAlert,
    FeedCapitalPing,
    FeedDeploymentSystem,
    FeedEvent,
    FeedMonitoredSystem,
)
from feed.tests.helpers import make_killmail_payload
from feed.tests.test_amarr_fleet_pings import (
    _amarr_event,
    make_amarr_fleet_ping_channel,
)
from feed.tests.test_capital_pings import (
    _seed_ship_types,
    make_capital_ping_channel,
    make_test_solar_system,
)
from intel.services.recent import _build_recent

HOME_CAPITAL_CHANNEL = 555001
HOME_AMARR_CHANNEL = 555002
CAMPAIGN_INTEL = 777001

ASSAH = 30003003
# In range of Assah (Providence area), far from Amamake.
PROVI_NEAR = 30003004
# In the Providence area but out of range of Assah.
PROVI_FAR = 30003005
# Inside the deployment and within range of both Amamake and Assah.
SHARED = 30002538
PROVIDENCE = 10000047


def _ly(value: float) -> float:
    return value * METERS_PER_LIGHT_YEAR


def _capital_kill(killmail_id: int, solar_system_id: int) -> dict:
    return make_killmail_payload(
        killmail_id,
        solar_system_id=solar_system_id,
        ship_type_id=17715,
        attacker_ship_type_id=73790,
        attacker_count=4,
        faction_id=FACTION_AMARR,
        killmail_time=datetime(2026, 11, 29, 17, 0, 0, tzinfo=dt_tz.utc),
    )


def _discord_client() -> MagicMock:
    client = MagicMock()
    counter = iter(range(900000001, 900009999))

    def create_message(channel_id, payload):
        response = MagicMock()
        response.json.return_value = {"id": str(next(counter))}
        return response

    client.create_message.side_effect = create_message
    return client


def _posted_channels(client: MagicMock) -> list[int]:
    return [
        call.kwargs["channel_id"]
        for call in client.create_message.call_args_list
    ]


class DeploymentTheaterTestCase(TestCase):
    """A campaign deploying to the Providence region, staging from Assah."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _seed_ship_types()
        make_test_solar_system(
            solar_system_id=AMAMAKE_SOLAR_SYSTEM_ID,
            name="Amamake",
            position_x=0.0,
            position_y=0.0,
            position_z=0.0,
        )
        make_test_solar_system(
            solar_system_id=SHARED,
            name="Vard",
            position_x=_ly(3),
            position_y=0.0,
            position_z=0.0,
        )
        make_test_solar_system(
            solar_system_id=ASSAH,
            name="Assah",
            position_x=_ly(8),
            position_y=0.0,
            position_z=0.0,
        )
        make_test_solar_system(
            solar_system_id=PROVI_NEAR,
            name="Provi Near",
            position_x=_ly(13),
            position_y=0.0,
            position_z=0.0,
        )
        make_test_solar_system(
            solar_system_id=PROVI_FAR,
            name="Provi Far",
            position_x=_ly(30),
            position_y=0.0,
            position_z=0.0,
        )
        FeedMonitoredSystem.objects.create(
            solar_system_id=SHARED, name="Vard", is_home=True
        )

    def setUp(self):
        make_capital_ping_channel(channel_id=HOME_CAPITAL_CHANNEL)
        make_amarr_fleet_ping_channel(channel_id=HOME_AMARR_CHANNEL)
        self.campaign = make_campaign(
            channels={"intel": CAMPAIGN_INTEL},
            staging_system_id=ASSAH,
            capital_watch_light_years=7.0,
        )
        CampaignArea.objects.create(
            campaign=self.campaign,
            scope=AreaScope.REGION,
            region_id=PROVIDENCE,
            name="Providence",
        )
        areas = patch(
            "campaigns.services.deployments.systems_in_area",
            return_value={PROVI_NEAR, PROVI_FAR, SHARED},
        )
        areas.start()
        self.addCleanup(areas.stop)
        names = patch(
            "feed.helpers.eve_names._resolve_universe_names_via_esi",
            side_effect=lambda ids, missing_label="Entity": {
                int(entity_id): f"{missing_label} {entity_id}"
                for entity_id in ids
            },
        )
        names.start()
        self.addCleanup(names.stop)
        deployments.sync_deployment(self.campaign)

    # --- Theater rows -----------------------------------------------------

    def test_sync_adds_campaign_and_area_systems(self):
        self.assertEqual(
            set(
                FeedDeploymentSystem.objects.filter(
                    campaign_id=self.campaign.id
                ).values_list("solar_system_id", flat=True)
            ),
            {KAMELA, PROVI_NEAR, PROVI_FAR, SHARED},
        )
        near = FeedMonitoredSystem.objects.get(solar_system_id=PROVI_NEAR)
        self.assertTrue(near.is_active)
        self.assertFalse(near.is_home)
        self.assertEqual(near.source, FeedMonitoredSystem.Source.CAMPAIGN)
        # A Home system in the deployment stays Home.
        self.assertTrue(
            FeedMonitoredSystem.objects.get(solar_system_id=SHARED).is_home
        )

    def test_finished_campaign_drops_its_systems(self):
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save(update_fields=["status"])
        result = deployments.sync_all_deployments()
        self.assertEqual(result["campaigns"], 0)
        self.assertFalse(FeedDeploymentSystem.objects.exists())
        self.assertFalse(
            FeedMonitoredSystem.objects.get(
                solar_system_id=PROVI_NEAR
            ).is_active
        )
        # Home rows are never turned off by a deployment ending.
        self.assertTrue(
            FeedMonitoredSystem.objects.get(solar_system_id=SHARED).is_active
        )

    def test_deleted_campaign_rows_are_cleared(self):
        self.campaign.delete()
        deployments.sync_all_deployments()
        self.assertFalse(FeedDeploymentSystem.objects.exists())

    # --- Capital alerts ---------------------------------------------------

    @patch("feed.helpers.capital_pings.DiscordClient")
    def test_deployment_capital_goes_to_coordination_intel(self, client_cls):
        client = client_cls.return_value = _discord_client()
        self.assertTrue(
            maybe_notify_capital_kill(_capital_kill(1001, PROVI_NEAR))
        )
        self.assertEqual(_posted_channels(client), [CAMPAIGN_INTEL])
        payload = client.create_message.call_args.kwargs["payload"]
        embed = payload["embeds"][0]
        self.assertIn("**Distance from Assah:** 5.0 LY", embed["description"])
        self.assertEqual(embed["footer"]["text"], "Test Push")
        self.assertIn("/campaigns/test-push/", embed["url"])
        alert = FeedCapitalAlert.objects.get()
        self.assertEqual(alert.campaign_id, self.campaign.id)
        self.assertEqual(
            FeedCapitalPing.objects.get().scope, f"campaign:{self.campaign.id}"
        )

    @patch("feed.helpers.capital_pings.DiscordClient")
    def test_overlap_alerts_home_and_deployment_once_each(self, client_cls):
        client = client_cls.return_value = _discord_client()
        kill = _capital_kill(1002, SHARED)
        self.assertTrue(maybe_notify_capital_kill(kill))
        self.assertFalse(maybe_notify_capital_kill(kill))
        self.assertEqual(
            sorted(_posted_channels(client)),
            sorted([HOME_CAPITAL_CHANNEL, CAMPAIGN_INTEL]),
        )
        descriptions = [
            call.kwargs["payload"]["embeds"][0]["description"]
            for call in client.create_message.call_args_list
        ]
        self.assertTrue(
            any("Distance from Amamake:** 3.0" in d for d in descriptions)
        )
        self.assertTrue(
            any("Distance from Assah:** 5.0" in d for d in descriptions)
        )
        self.assertEqual(
            set(FeedCapitalPing.objects.values_list("scope", flat=True)),
            {"home", f"campaign:{self.campaign.id}"},
        )
        self.assertEqual(FeedCapitalAlert.objects.count(), 2)

    @patch("feed.helpers.capital_pings.DiscordClient")
    def test_out_of_staging_range_is_skipped(self, client_cls):
        client = client_cls.return_value = _discord_client()
        self.assertFalse(
            maybe_notify_capital_kill(_capital_kill(1003, PROVI_FAR))
        )
        client.create_message.assert_not_called()

    @patch("feed.helpers.capital_pings.DiscordClient")
    def test_no_staging_system_means_no_deployment_capitals(self, client_cls):
        client = client_cls.return_value = _discord_client()
        self.campaign.staging_system_id = None
        self.campaign.save(update_fields=["staging_system_id"])
        self.assertFalse(
            maybe_notify_capital_kill(_capital_kill(1004, PROVI_NEAR))
        )
        self.assertTrue(maybe_notify_capital_kill(_capital_kill(1005, SHARED)))
        self.assertEqual(_posted_channels(client), [HOME_CAPITAL_CHANNEL])

    @patch("feed.helpers.capital_pings.DiscordClient")
    def test_linked_servers_do_not_get_capitals(self, client_cls):
        client = client_cls.return_value = _discord_client()
        self.campaign.coordinator_scopes = ["structures", "timers", "fleets"]
        self.campaign.save(update_fields=["coordinator_scopes"])
        make_link(
            campaign=self.campaign, guild_id=555, channels={"intel": 888001}
        )
        maybe_notify_capital_kill(_capital_kill(1006, PROVI_NEAR))
        self.assertEqual(_posted_channels(client), [CAMPAIGN_INTEL])

    @patch("feed.helpers.capital_pings.DiscordClient")
    def test_bad_staging_system_skips_only_its_theater(self, client_cls):
        client = client_cls.return_value = _discord_client()
        bad = 99999999
        self.campaign.staging_system_id = bad
        self.campaign.save(update_fields=["staging_system_id"])

        def distance(a, b):
            if bad in (a, b):
                raise RuntimeError("unknown system")
            return light_years_between_systems(a, b)

        with patch(
            "feed.helpers.capital_pings.light_years_between_systems",
            side_effect=distance,
        ), self.assertLogs("feed.helpers.capital_pings", "ERROR"):
            self.assertTrue(
                maybe_notify_capital_kill(_capital_kill(1007, SHARED))
            )
        self.assertEqual(_posted_channels(client), [HOME_CAPITAL_CHANNEL])

    def test_staging_system_must_exist(self):
        self.campaign.staging_system_id = 99999999
        with self.assertRaises(ValidationError) as caught:
            self.campaign.clean()
        self.assertIn("staging_system_id", caught.exception.message_dict)
        self.campaign.staging_system_id = ASSAH
        self.campaign.clean()
        self.campaign.staging_system_id = None
        self.campaign.clean()

    def test_sync_only_revives_campaign_rows(self):
        manual = FeedMonitoredSystem.objects.create(
            solar_system_id=PROVI_NEAR + 1000,
            name="Manual",
            source=FeedMonitoredSystem.Source.MANUAL,
            is_home=False,
            is_active=False,
        )
        warzone = FeedMonitoredSystem.objects.create(
            solar_system_id=PROVI_NEAR + 1001,
            name="Warzone",
            source=FeedMonitoredSystem.Source.FW_WARZONE,
            is_home=True,
            is_active=False,
        )
        own = FeedMonitoredSystem.objects.get(solar_system_id=PROVI_NEAR)
        own.is_active = False
        own.save(update_fields=["is_active"])
        deployments._monitor(  # pylint: disable=protected-access
            {manual.solar_system_id, warzone.solar_system_id, PROVI_NEAR}
        )
        manual.refresh_from_db()
        warzone.refresh_from_db()
        own.refresh_from_db()
        self.assertFalse(manual.is_active)
        self.assertFalse(warzone.is_active)
        self.assertTrue(own.is_active)

    def test_structure_changes_sync_the_deployment(self):
        with patch(
            "campaigns.signals.deployments.sync_deployment"
        ) as sync, self.captureOnCommitCallbacks(execute=True):
            structure = CampaignStructure.objects.create(
                campaign=self.campaign,
                name="Keepstar",
                structure_type="keepstar",
                solar_system_id=PROVI_NEAR,
            )
        sync.assert_called_once()
        with patch(
            "campaigns.signals.deployments.sync_deployment"
        ) as sync, self.captureOnCommitCallbacks(execute=True):
            structure.delete()
        sync.assert_called_once()

    # --- Amarr fleet alerts -----------------------------------------------

    @patch("feed.helpers.amarr_fleet_pings.DiscordClient")
    def test_deployment_only_fleet_skips_the_alliance(self, client_cls):
        client = client_cls.return_value = _discord_client()
        event = _amarr_event(
            cluster_key=f"fleet_active:{PROVI_FAR}:500003:x",
            system_id=PROVI_FAR,
            system_name="Provi Far",
        )
        self.assertTrue(maybe_notify_amarr_fleet(event))
        self.assertEqual(_posted_channels(client), [CAMPAIGN_INTEL])
        alert = FeedAmarrFleetAlert.objects.get()
        self.assertEqual(alert.campaign_id, self.campaign.id)
        embed = client.create_message.call_args.kwargs["payload"]["embeds"][0]
        self.assertEqual(embed["footer"]["text"], "Test Push")

    @patch("feed.helpers.amarr_fleet_pings.DiscordClient")
    def test_home_deployment_fleet_alerts_both_once(self, client_cls):
        client = client_cls.return_value = _discord_client()
        event = _amarr_event(
            cluster_key=f"fleet_active:{SHARED}:500003:x",
            system_id=SHARED,
            system_name="Vard",
        )
        self.assertTrue(maybe_notify_amarr_fleet(event))
        maybe_notify_amarr_fleet(event)
        self.assertEqual(
            sorted(_posted_channels(client)),
            sorted([HOME_AMARR_CHANNEL, CAMPAIGN_INTEL]),
        )
        self.assertEqual(
            set(FeedAmarrFleetPing.objects.values_list("scope", flat=True)),
            {"home", f"campaign:{self.campaign.id}"},
        )

    # --- Home-only views --------------------------------------------------

    def test_feed_and_intel_show_home_only(self):
        _amarr_event(
            cluster_key="fleet_active:far",
            system_id=PROVI_FAR,
            system_name="Provi Far",
        )
        _amarr_event(
            cluster_key="fleet_active:shared",
            system_id=SHARED,
            system_name="Vard",
        )
        # A card without a system (a fleet's kills) stays in the feed.
        FeedEvent.objects.create(
            kind=FeedEvent.Kind.FLEET_KILLS,
            occurred_at=timezone.now(),
            title="Our fleet",
            accent=FeedEvent.Accent.COMBAT,
            payload={"fleet_id": 1},
            rollup_code="fleet_kills",
            source_type="fleet",
            source_id=1,
        )
        items = Client().get("/api/feed/").json()["items"]
        self.assertEqual(
            sorted(item["title"] for item in items),
            ["Medium Amarr fleet active", "Our fleet"],
        )
        self.assertEqual(
            [
                item["payload"]["system_id"]
                for item in items
                if "system_id" in item["payload"]
            ],
            [SHARED],
        )

        now = timezone.now()
        for campaign_id in (None, self.campaign.id):
            FeedCapitalAlert.objects.create(
                solar_system_id=SHARED,
                system_name="Vard",
                distance_ly=3.0,
                campaign_id=campaign_id,
                last_activity_at=now,
            )
            FeedAmarrFleetAlert.objects.create(
                solar_system_id=SHARED,
                system_name="Vard",
                title="Fleet",
                cluster_key="k",
                campaign_id=campaign_id,
                last_activity_at=now,
                fight_at=now,
            )
        kinds = [item["kind"] for item in _build_recent()["items"]]
        self.assertEqual(len(kinds), 2)
        self.assertEqual(FeedEvent.objects.count(), 3)


class SweepResilienceTestCase(TestCase):
    def test_deployment_sync_error_does_not_stop_the_sweep(self):
        with patch(
            "campaigns.tasks.deployments.sync_all_deployments",
            side_effect=RuntimeError("boom"),
        ), patch(
            "campaigns.tasks.attribution.sweep_recent",
            return_value={"swept": 0},
        ) as sweep, self.assertLogs(
            "campaigns.tasks", "ERROR"
        ):
            result = tasks.sweep_campaign_killmails()
        sweep.assert_called_once_with(hours=4)
        self.assertEqual(result, {"swept": 0})

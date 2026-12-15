"""Allied FCs' campaign fleets: create and manage rules, the live audience,
pings, lists, invites, auto-cancel, metrics and SRP
(docs/campaigns/ally-fleets.md)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.db.models import signals
from django.test import Client, override_settings
from django.utils import timezone

from app.test import TestCase
from app.testing import make_token
from campaigns.models import (
    CampaignRoleKind,
    CampaignRoleMember,
    CampaignStatus,
)
from campaigns.services import discord_posts
from campaigns.services import roles as role_service
from campaigns.tests.helpers import grant, make_campaign
from eveonline.models import EveLocation
from fleets.endpoints.private.invites import can_manage_invites
from fleets.helpers.ally_fleets import (
    cancel_orphaned_ally_fleets,
    hostable_campaigns,
    srp_denied,
)
from fleets.helpers.copy_fleet import copy_fleet
from fleets.helpers.metrics import led_fleets
from fleets.models import EveFleet, EveFleetAudience
from fleets.signals import fleet_on_schedule_message
from fleets.tasks import update_fleet_schedule
from fleets.tests import setup_fleet_reference_data
from srp.fleet_candidates import get_candidate_fleets_queryset
from tribes.tests.publishing_fixtures import make_user

BASE_URL = "/api/fleets"
VIEW = ("view_evefleet",)
FC_PERMS = ("view_evefleet", "add_evefleet")


def setUpModule():
    signals.post_save.disconnect(
        sender=EveFleet, dispatch_uid="update_fleet_schedule_on_save"
    )


def tearDownModule():
    # pylint: disable-next=import-outside-toplevel
    from fleets.signals import update_fleet_schedule_on_save

    signals.post_save.connect(
        update_fleet_schedule_on_save,
        sender=EveFleet,
        dispatch_uid="update_fleet_schedule_on_save",
    )


def give_role(campaign, user, kind=CampaignRoleKind.FC):
    role = next(
        r for r in role_service.ensure_roles(campaign) if r.kind == kind
    )
    character = user.eveplayer.primary_character
    return CampaignRoleMember.objects.create(
        role=role,
        source=CampaignRoleMember.Source.SITE,
        character_id=character.character_id,
        character_name=character.character_name,
        user=user,
    )


class AllyFleetTestBase(TestCase):
    def setUp(self):
        super().setUp()
        setup_fleet_reference_data()
        self.audience = EveFleetAudience.objects.get(name="Test Audience")
        self.audience.discord_channel_id = 4242
        self.audience.save()
        self.campaign = make_campaign()
        self.campaign.ally_fleet_audience = self.audience
        self.campaign.save()
        # Allied pilots: on the site with a character, no alliance rights.
        self.ally_fc = make_user("ally_fc", character_name="Ally FC")
        self.ally_membership = give_role(self.campaign, self.ally_fc)
        self.other_ally = make_user("other_ally")
        give_role(self.campaign, self.other_ally)
        self.stranger = make_user("stranger")
        self.member = make_user("member", perms=VIEW)
        self.alliance_fc = make_user("alliance_fc", perms=FC_PERMS)
        give_role(self.campaign, self.alliance_fc)
        self.manager = make_user("director", perms=FC_PERMS)
        grant(self.manager, "view_campaign", "change_campaign")

    def call(self, method, path, user, data=None):
        kwargs = {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}
        if data is not None:
            kwargs["data"] = data
            kwargs["content_type"] = "application/json"
        return getattr(Client(), method)(f"{BASE_URL}{path}", **kwargs)

    def payload(self, **fields):
        values = {
            "type": "non_strategic",
            "description": "Joint push",
            "start_time": (timezone.now() + timedelta(hours=3)).isoformat(),
            "audience_id": 0,
            "host_campaign_id": self.campaign.id,
            "location_id": EveLocation.objects.first().location_id,
        }
        values.update(fields)
        return values

    def ally_fleet(self, **fields) -> EveFleet:
        values = {
            "type": "non_strategic",
            "description": "Joint push",
            "start_time": timezone.now() + timedelta(hours=2),
            "created_by": self.ally_fc,
            "campaign": self.campaign,
            "ally_fleet": True,
            "location": EveLocation.objects.first(),
            "status": "pending",
        }
        values.update(fields)
        return EveFleet.objects.create(**values)


@patch("fleets.endpoints.helpers.queue_channel_message")
class CreateTests(AllyFleetTestBase):
    def test_allied_fc_schedules_for_the_campaign(self, queue):
        response = self.call("post", "", self.ally_fc, self.payload())
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body["ally_fleet"])
        fleet = EveFleet.objects.get(id=body["id"])
        self.assertTrue(fleet.ally_fleet)
        self.assertEqual(fleet.campaign, self.campaign)
        # No audience of its own: the campaign's, read live.
        self.assertIsNone(fleet.audience)
        self.assertEqual(fleet.effective_audience, self.audience)
        self.assertEqual(body["audience"], self.audience.name)
        self.assertFalse(fleet.invite_only)
        queue.assert_not_called()

    def test_needs_the_fc_role_on_that_campaign(self, mock_queue):
        response = self.call("post", "", self.stranger, self.payload())
        self.assertEqual(response.status_code, 403)
        recon = make_user("recon")
        give_role(self.campaign, recon, CampaignRoleKind.RECON)
        response = self.call("post", "", recon, self.payload())
        self.assertEqual(response.status_code, 403)
        self.assertIn("FC role", response.json()["detail"])
        self.assertFalse(EveFleet.objects.exists())

    def test_alliance_fc_picks_the_campaign_instead(self, mock_queue):
        response = self.call("post", "", self.alliance_fc, self.payload())
        self.assertEqual(response.status_code, 400)

    def test_refuses_npsi_private_and_closed_campaigns(self, mock_queue):
        response = self.call(
            "post", "", self.ally_fc, self.payload(type="npsi")
        )
        self.assertEqual(response.status_code, 400)
        response = self.call(
            "post", "", self.ally_fc, self.payload(invite_only=True)
        )
        self.assertEqual(response.status_code, 403)
        self.campaign.status = "completed"
        self.campaign.save()
        response = self.call("post", "", self.ally_fc, self.payload())
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EveFleet.objects.exists())

    def test_refuses_a_group_host_too(self, mock_queue):
        response = self.call(
            "post", "", self.ally_fc, self.payload(host_group_id=1)
        )
        self.assertEqual(response.status_code, 400)


class FormReferenceTests(AllyFleetTestBase):
    def test_campaign_hosts_lists_the_allied_fcs_campaigns(self):
        self.campaign.cover_image_url = "https://img.example/cover.jpg"
        self.campaign.save()
        response = self.call("get", "/campaign-hosts", self.ally_fc)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            [
                {
                    "id": self.campaign.id,
                    "name": self.campaign.name,
                    "slug": self.campaign.slug,
                    "audience_name": self.audience.name,
                    "cover_image_url": "https://img.example/cover.jpg",
                }
            ],
        )
        for user in (self.alliance_fc, self.stranger):
            self.assertEqual(
                self.call("get", "/campaign-hosts", user).json(), []
            )

    def test_allied_fc_gets_the_form_types(self):
        response = self.call("get", "/types", self.ally_fc)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), ["strategic", "non_strategic", "training"]
        )
        response = self.call("get", "/types", self.stranger)
        self.assertEqual(response.status_code, 403)

    def test_closed_campaigns_are_not_hostable(self):
        self.campaign.status = "completed"
        self.campaign.save()
        self.assertEqual(hostable_campaigns(self.ally_fc), [])

    def preview(self):
        return self.call(
            "post",
            "/ping-preview",
            self.ally_fc,
            {"type": "non_strategic", "host_campaign_id": self.campaign.id},
        )

    def test_preview_is_the_campaign_ping(self):
        response = self.preview()
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body["has_channel"])
        self.assertIn(
            self.campaign.name.upper(),
            body["payload"]["embeds"][0]["description"],
        )

    def test_preview_warns_when_it_would_ping_nowhere(self):
        self.campaign.ally_fleet_audience = None
        self.campaign.save()
        response = self.preview()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()["has_channel"])
        self.campaign.coordination_fleets_channel_id = 77
        self.campaign.save()
        self.assertTrue(self.preview().json()["has_channel"])


@patch("fleets.endpoints.helpers.queue_channel_message")
class ManageTests(AllyFleetTestBase):
    def test_fc_edits_but_cannot_move_it(self, mock_queue):
        fleet = self.ally_fleet()
        other = EveFleetAudience.objects.create(name="Elsewhere")
        response = self.call(
            "patch",
            f"/{fleet.id}",
            self.ally_fc,
            {"description": "New plan", "audience_id": other.id},
        )
        self.assertEqual(response.status_code, 200, response.content)
        fleet.refresh_from_db()
        self.assertEqual(fleet.description, "New plan")
        self.assertIsNone(fleet.audience)

        other_campaign = make_campaign(slug="other", short_code="OTH")
        response = self.call(
            "patch",
            f"/{fleet.id}",
            self.ally_fc,
            {"campaign_id": other_campaign.id},
        )
        self.assertEqual(response.status_code, 400)
        response = self.call(
            "patch", f"/{fleet.id}", self.ally_fc, {"type": "npsi"}
        )
        self.assertEqual(response.status_code, 400)

    def test_other_role_holders_cannot_but_managers_can(self, mock_queue):
        fleet = self.ally_fleet()
        response = self.call(
            "patch", f"/{fleet.id}", self.other_ally, {"description": "x"}
        )
        self.assertEqual(response.status_code, 403)
        response = self.call(
            "patch", f"/{fleet.id}", self.manager, {"description": "y"}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            self.call("delete", f"/{fleet.id}", self.other_ally).status_code,
            403,
        )
        self.assertEqual(
            self.call("delete", f"/{fleet.id}", self.manager).status_code,
            200,
        )

    def test_detail_says_who_manages_it(self, mock_queue):
        fleet = self.ally_fleet()
        response = self.call("get", f"/{fleet.id}", self.ally_fc)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["ally_fleet"])
        self.assertTrue(response.json()["can_manage"])
        self.assertFalse(response.json()["srp_covered"])
        manager_view = self.call("get", f"/{fleet.id}", self.manager).json()
        self.assertTrue(manager_view["can_manage"])
        member_view = self.call("get", f"/{fleet.id}", self.member).json()
        self.assertFalse(member_view["can_manage"])

    def test_copy_stays_with_the_campaign(self, mock_queue):
        fleet = self.ally_fleet()
        result = copy_fleet(
            user=self.ally_fc,
            source=fleet,
            start_time=timezone.now() + timedelta(days=1),
        )
        self.assertFalse(isinstance(result, tuple), result)
        self.assertTrue(result.fleet.ally_fleet)
        self.assertEqual(result.fleet.campaign, self.campaign)
        denied = copy_fleet(
            user=self.ally_fc,
            source=fleet,
            start_time=self.campaign.end_at + timedelta(days=1),
        )
        self.assertEqual(denied[0], 400)

    def test_allied_fc_sends_no_invite_waves(self, mock_queue):
        fleet = self.ally_fleet()
        self.assertFalse(can_manage_invites(self.ally_fc, fleet))
        self.assertTrue(can_manage_invites(self.alliance_fc, fleet))

    @patch("fleets.endpoints.fleet.post_fleet_pre_ping.send_discord_pre_ping")
    def test_allied_fc_cannot_pre_ping(self, send, mock_queue):
        fleet = self.ally_fleet()
        response = self.call("post", f"/{fleet.id}/preping", self.ally_fc)
        self.assertEqual(response.status_code, 400, response.content)
        send.assert_not_called()


class AudienceTests(AllyFleetTestBase):
    @patch("fleets.models.queue_channel_message")
    def test_start_ping_follows_the_campaign_setting(self, queue):
        fleet = self.ally_fleet()
        fleet.notify_discord()
        self.assertEqual(queue.call_args.args[0], 4242)

        moved = EveFleetAudience.objects.create(
            name="Coalition", discord_channel_id=5151
        )
        self.campaign.ally_fleet_audience = moved
        self.campaign.save()
        fleet = EveFleet.objects.get(id=fleet.id)
        fleet.notify_discord()
        self.assertEqual(queue.call_args.args[0], 5151)

    @patch("fleets.models.queue_channel_message")
    def test_no_audience_no_alliance_ping(self, queue):
        self.campaign.ally_fleet_audience = None
        self.campaign.save()
        self.ally_fleet().notify_discord()
        queue.assert_not_called()

    def test_listed_on_the_campaign_page_without_an_audience(self):
        fleet = self.ally_fleet()
        listed = self.call("get", "/v3?fleet_filter=upcoming", self.member)
        self.assertIn(fleet.id, [row["id"] for row in listed.json()])

        self.campaign.ally_fleet_audience = None
        self.campaign.save()
        listed = self.call("get", "/v3?fleet_filter=upcoming", self.member)
        self.assertNotIn(fleet.id, [row["id"] for row in listed.json()])
        listed = self.call(
            "get",
            f"/v3?fleet_filter=upcoming&campaign_id={self.campaign.id}",
            self.member,
        )
        self.assertIn(fleet.id, [row["id"] for row in listed.json()])

    def test_relayed_voice_is_a_link_not_a_mention(self):
        def ping(relay):
            payload = discord_posts.campaign_ping_payload(
                self.campaign,
                fleet_id=1,
                fleet_type="Non Strategic Operation",
                location_name=None,
                fc=None,
                alt=None,
                description="Joint push",
                voice=("<#123>", "https://discord.com/channels/1/123"),
                voice_channel_name="Ops 1",
                relay=relay,
            )
            return payload["embeds"][0]["description"]

        self.assertIn(
            "[Ops 1](https://discord.com/channels/1/123)", ping(relay=True)
        )
        self.assertIn("<#123>", ping(relay=False))


@override_settings(DISCORD_FLEET_EMOJIS={})
@patch("fleets.tasks.FLEET_SCHEDULE_CHANNEL_ID", 12345)
@patch("fleets.tasks.discord_client")
class AllianceScheduleTests(AllyFleetTestBase):
    """The alliance #schedule message lists allied fleets even when the
    campaign picked no alliance audience ("Campaign channels only")."""

    def setUp(self):
        super().setUp()
        self.campaign.ally_fleet_audience = None
        self.campaign.save()

    def schedule_content(self, discord_client) -> str:
        discord_client.get_messages.return_value = []
        discord_client.create_message.reset_mock()
        update_fleet_schedule()
        return discord_client.create_message.call_args[1]["payload"]["content"]

    @staticmethod
    def stamp(fleet) -> str:
        return f"<t:{int(fleet.start_time.timestamp())}>"

    def test_listed_without_an_audience(self, discord_client):
        fleet = self.ally_fleet()
        content = self.schedule_content(discord_client)
        self.assertIn(self.stamp(fleet), content)
        self.assertIn("Ally FC", content)
        self.assertIn(f"**{fleet.location.location_name}**", content)
        self.assertTrue(fleet_on_schedule_message(fleet))

    def test_listed_in_scheduled_and_paused_campaigns(self, discord_client):
        fleet = self.ally_fleet()
        for status in (CampaignStatus.SCHEDULED, CampaignStatus.PAUSED):
            self.campaign.status = status
            self.campaign.save()
            content = self.schedule_content(discord_client)
            self.assertIn(self.stamp(fleet), content, status)

    def test_not_listed_once_the_campaign_is_over(self, discord_client):
        fleet = self.ally_fleet()
        for status in (
            CampaignStatus.COMPLETED,
            CampaignStatus.ARCHIVED,
            CampaignStatus.DRAFT,
        ):
            self.campaign.status = status
            self.campaign.save()
            fleet = EveFleet.objects.get(id=fleet.id)
            self.assertNotIn(
                self.stamp(fleet), self.schedule_content(discord_client)
            )
            self.assertFalse(fleet_on_schedule_message(fleet), status)

    def test_not_listed_for_an_undisclosed_campaign(self, discord_client):
        self.campaign.undisclosed = True
        self.campaign.save()
        fleet = self.ally_fleet()
        self.assertNotIn(
            self.stamp(fleet), self.schedule_content(discord_client)
        )
        self.assertFalse(fleet_on_schedule_message(fleet))

    def test_cancelled_allied_fleet_not_listed(self, discord_client):
        fleet = self.ally_fleet(status="cancelled")
        self.assertNotIn(
            self.stamp(fleet), self.schedule_content(discord_client)
        )

    def test_picked_audience_still_decides(self, discord_client):
        """A picked audience keeps deciding, as before: one that stays off
        the schedule keeps its fleets off it."""
        quiet = EveFleetAudience.objects.create(
            name="Quiet", add_to_schedule=False
        )
        self.campaign.ally_fleet_audience = quiet
        self.campaign.save()
        fleet = self.ally_fleet()
        self.assertNotIn(
            self.stamp(fleet), self.schedule_content(discord_client)
        )
        self.assertFalse(fleet_on_schedule_message(fleet))

    @patch("fleets.tasks.queue_fleet_schedule_refresh")
    def test_campaign_changes_refresh_the_schedule(
        self, refresh, discord_client
    ):
        del discord_client
        self.ally_fleet()
        self.campaign.name = "Renamed"
        self.campaign.save()
        refresh.assert_not_called()
        self.campaign.undisclosed = True
        self.campaign.save()
        refresh.assert_called_once()
        refresh.reset_mock()
        self.campaign.undisclosed = False
        self.campaign.status = CampaignStatus.DRAFT
        self.campaign.save()
        refresh.assert_called_once()

    @patch("fleets.tasks.queue_fleet_schedule_refresh")
    def test_campaign_change_without_allied_fleets_is_quiet(
        self, refresh, discord_client
    ):
        del discord_client
        self.campaign.undisclosed = True
        self.campaign.save()
        refresh.assert_not_called()

    def test_listed_once_with_an_audience(self, discord_client):
        self.campaign.ally_fleet_audience = self.audience
        self.campaign.save()
        fleet = self.ally_fleet()
        content = self.schedule_content(discord_client)
        self.assertEqual(content.count(self.stamp(fleet)), 1)


class AutoCancelTests(AllyFleetTestBase):
    def test_removing_the_fc_role_cancels_pending_fleets(self):
        fleet = self.ally_fleet()
        started = self.ally_fleet(status="active")
        kept = self.ally_fleet(created_by=self.other_ally)
        with self.captureOnCommitCallbacks(execute=True):
            self.ally_membership.delete()
        fleet.refresh_from_db()
        started.refresh_from_db()
        kept.refresh_from_db()
        self.assertEqual(fleet.status, "cancelled")
        self.assertEqual(started.status, "active")
        self.assertEqual(kept.status, "pending")

    def test_closing_the_campaign_cancels_them(self):
        fleet = self.ally_fleet()
        with self.captureOnCommitCallbacks(execute=True):
            self.campaign.status = "completed"
            self.campaign.save()
        fleet.refresh_from_db()
        self.assertEqual(fleet.status, "cancelled")

    def test_fleets_whose_fc_can_still_host_stay(self):
        fleet = self.ally_fleet()
        self.assertEqual(cancel_orphaned_ally_fleets(self.campaign), 0)
        fleet.refresh_from_db()
        self.assertEqual(fleet.status, "pending")


class NumbersTests(AllyFleetTestBase):
    def test_left_out_of_alliance_metrics(self):
        allied = self.ally_fleet()
        ours = self.ally_fleet(
            created_by=self.alliance_fc,
            ally_fleet=False,
            audience=self.audience,
        )
        led = set(led_fleets().values_list("id", flat=True))
        self.assertIn(ours.id, led)
        self.assertNotIn(allied.id, led)

    def test_srp_only_when_the_campaign_covers_it(self):
        fleet = self.ally_fleet(start_time=timezone.now())
        self.assertEqual(srp_denied(fleet)[0], 403)
        ids = get_candidate_fleets_queryset(timezone.now()).values_list(
            "id", flat=True
        )
        self.assertNotIn(fleet.id, ids)

        self.campaign.ally_fleet_srp = True
        self.campaign.save()
        fleet.refresh_from_db()
        self.assertIsNone(srp_denied(fleet))
        ids = get_candidate_fleets_queryset(timezone.now()).values_list(
            "id", flat=True
        )
        self.assertIn(fleet.id, ids)


class SettingsTests(AllyFleetTestBase):
    def patch_settings(self, user, data):
        return Client().patch(
            f"/api/campaigns/{self.campaign.slug}/settings",
            data=data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    @patch("fleets.tasks.queue_fleet_schedule_refresh")
    def test_managers_pick_the_audience_and_srp(self, refresh):
        response = self.patch_settings(
            self.manager, {"ally_fleet_audience_id": 0, "ally_fleet_srp": True}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIsNone(response.json()["ally_fleet_audience_id"])
        self.assertTrue(response.json()["ally_fleet_srp"])
        refresh.assert_called_once()
        response = self.patch_settings(
            self.manager, {"ally_fleet_audience_id": self.audience.id}
        )
        self.assertEqual(
            response.json()["ally_fleet_audience_id"], self.audience.id
        )

    def test_refuses_hidden_unknown_and_non_fc_picks(self):
        hidden = EveFleetAudience.objects.create(name="Leaders", hidden=True)
        for audience_id in (hidden.id, 999999):
            response = self.patch_settings(
                self.manager, {"ally_fleet_audience_id": audience_id}
            )
            self.assertEqual(response.status_code, 400)
        self.manager.user_permissions.remove(
            Permission.objects.get(codename="add_evefleet")
        )
        response = self.patch_settings(
            self.manager, {"ally_fleet_audience_id": 0}
        )
        self.assertEqual(response.status_code, 403)
        # Saving the form unchanged is fine.
        response = self.patch_settings(
            self.manager, {"ally_fleet_audience_id": self.audience.id}
        )
        self.assertEqual(response.status_code, 200, response.content)

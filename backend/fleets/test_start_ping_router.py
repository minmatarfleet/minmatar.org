"""Start pings to registered channels (#3556): one per channel per fleet."""

from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from campaigns.models import CampaignDiscordLink
from campaigns.tests.helpers import make_campaign
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordPingSent,
)
from discord.forwarding.matching import Event, Owner
from discord.tasks import post_channel_ping
from discord.testing import without_discord_group_sync
from eveonline.models import EveAlliance, EveCorporation
from fleets.helpers import audience_rules
from fleets.helpers.start_ping_router import (
    matching_rules,
    rule_names,
    route_start_ping,
)
from fleets.models import EveFleet, EveFleetAudience
from tribes.models import Tribe, TribeGroup

AUDIENCE_CHANNEL = 10
OTHER_CHANNEL = 11
OURS = 104
THEIRS = 204


class StartPingRouterTest(TestCase):
    def setUp(self):
        super().setUp()
        self.audience = EveFleetAudience.objects.create(
            name="A", discord_channel_id=AUDIENCE_CHANNEL
        )
        self.campaign = make_campaign(
            status="active", coordination_fleets_channel_id=OURS
        )
        CampaignDiscordLink.objects.create(
            campaign=self.campaign,
            guild_id=555,
            guild_name="Allies",
            fleets_channel_id=THEIRS,
        )
        guild = DiscordGuild.objects.create(guild_id=900_355_630, name="G")
        self.guild = guild

    def _register(self, channel_id, owner=Owner.CORPORATION, **target):
        channel, _ = DiscordChannel.objects.get_or_create(
            channel_id=channel_id,
            defaults={
                "guild": self.guild,
                "name": "p",
                "channel_type": "text",
            },
        )
        return DiscordChannelForwardingRule.register(
            channel=channel,
            event=Event.FLEET_PING,
            owner=owner,
            **target,
        )

    def _fleet(self, **fields):
        defaults = {
            "type": "strategic",
            "status": "pending",
            "start_time": timezone.now() + timedelta(hours=1),
            "audience": self.audience,
        }
        defaults.update(fields)
        with patch("fleets.signals.queue_fleet_schedule_refresh"):
            return EveFleet.objects.create(**defaults)

    @contextmanager
    def _pings(self):
        """{channel_id: [payload]} of what start pings were queued."""
        sent = {}
        with patch.object(post_channel_ping, "apply_async") as queued:
            with patch("discord.outbox.post_discord_message_task"):
                with self.captureOnCommitCallbacks(execute=True):
                    yield sent
        for call in queued.call_args_list:
            row_id, payload, _ = call.kwargs["args"]
            row = DiscordChannelForwardingRule.objects.get(pk=row_id)
            sent.setdefault(row.channel.channel_id, []).append(payload)

    def test_the_audience_channel_gets_the_ping_once(self):
        fleet = self._fleet()

        with self._pings() as sent:
            fleet.notify_discord()

        self.assertEqual(list(sent), [AUDIENCE_CHANNEL])
        self.assertEqual(len(sent[AUDIENCE_CHANNEL]), 1)
        self.assertEqual(
            DiscordPingSent.objects.filter(
                fleet_id=fleet.id, channel_id=AUDIENCE_CHANNEL
            ).count(),
            1,
        )
        self.assertEqual(sent[AUDIENCE_CHANNEL][0]["content"], "@everyone")

    def test_a_restricted_audience_still_pings_its_own_channel(self):
        with without_discord_group_sync():
            self.audience.groups.add(Group.objects.create(name="Few"))
        fleet = self._fleet()

        with self._pings() as sent:
            fleet.notify_discord()

        self.assertEqual(list(sent), [AUDIENCE_CHANNEL])

    def test_an_edited_audience_channel_moves_the_ping(self):
        self.audience.discord_channel_id = OTHER_CHANNEL
        self.audience.save()
        with self._pings() as sent:
            self._fleet().notify_discord()
        self.assertEqual(list(sent), [OTHER_CHANNEL])

        self.audience.discord_channel_id = None
        self.audience.save()
        with self._pings() as sent:
            self._fleet().notify_discord()
        self.assertEqual(sent, {})

    def test_a_standing_fleet_or_gang_pings_like_any_fleet(self):
        for kind in ("standing", "gang"):
            with self.subTest(kind=kind):
                fleet = self._fleet(type=kind, campaign=self.campaign)
                with self._pings() as sent:
                    fleet.notify_discord()
                self.assertEqual(
                    sorted(sent), [AUDIENCE_CHANNEL, OURS, THEIRS]
                )

    def test_an_alliance_campaign_rule_pings_for_a_tribe_groups_fleet(self):
        tribe = Tribe.objects.create(name="Tribe", slug="tribe")
        group = TribeGroup.objects.create(
            tribe=tribe, name="Miners", discord_channel_id=OTHER_CHANNEL
        )
        war = 12
        self._register(war, Owner.ALLIANCE, campaign=self.campaign)
        for is_open, expected in ((True, [war]), (False, [])):
            with self.subTest(open_to_alliance=is_open):
                fleet = self._fleet(
                    campaign=self.campaign,
                    audience=None,
                    host_group=group,
                    open_to_alliance=is_open,
                )
                with self._pings() as sent:
                    fleet.notify_discord()
                ours = [c for c in sent if c not in (OURS, THEIRS)]
                self.assertEqual(ours, expected)
                for channel_id in expected:
                    ping = sent[channel_id][0]
                    self.assertEqual(ping["content"], "@everyone")
                    words = str(ping).upper()
                    self.assertIn("**AUDIENCE**: MINERS", words)
                    self.assertNotIn(self.campaign.name.upper(), words)

    def test_another_audiences_channel_is_left_alone(self):
        EveFleetAudience.objects.create(
            name="B", discord_channel_id=OTHER_CHANNEL
        )
        with self._pings() as sent:
            self._fleet().notify_discord()
        self.assertEqual(list(sent), [AUDIENCE_CHANNEL])

    def test_the_catch_up_copies_a_channel_saved_without_the_signal(self):
        EveFleetAudience.objects.filter(pk=self.audience.pk).update(
            discord_channel_id=OTHER_CHANNEL
        )
        audience_rules.sync_all()
        with self._pings() as sent:
            self._fleet().notify_discord()
        self.assertEqual(list(sent), [OTHER_CHANNEL])

    def test_a_campaign_rule_made_in_admin_survives_an_audience_save(self):
        self._register(
            OTHER_CHANNEL,
            Owner.ALLIANCE,
            campaign=self.campaign,
            audience=self.audience,
        )
        self.audience.save()
        with self._pings() as sent:
            self._fleet(campaign=self.campaign).notify_discord()
        self.assertEqual(
            sorted(sent), [AUDIENCE_CHANNEL, OTHER_CHANNEL, OURS, THEIRS]
        )

    def test_an_alliance_campaign_rule_pings_for_a_fleet_with_no_audience(
        self,
    ):
        self._register(OTHER_CHANNEL, Owner.ALLIANCE, campaign=self.campaign)
        fleet = self._fleet(
            campaign=self.campaign, audience=None, ally_fleet=True
        )

        with self._pings() as sent:
            fleet.notify_discord()

        self.assertEqual(sorted(sent), [OTHER_CHANNEL, OURS, THEIRS])
        self.assertTrue(sent[OTHER_CHANNEL][0]["embeds"])

    def test_routing_again_sends_nothing(self):
        fleet = self._fleet()
        with self._pings():
            route_start_ping(fleet)

        with self._pings() as sent:
            route_start_ping(fleet)

        self.assertEqual(sent, {})

    def test_campaign_fleet_start_and_status_change_ping_once_each(self):
        fleet = self._fleet(campaign=self.campaign)

        with self._pings() as started:
            fleet.notify_discord()
        with self._pings() as changed:
            with patch("fleets.signals.queue_fleet_schedule_refresh"):
                fleet.activate()

        self.assertEqual(sorted(started), [AUDIENCE_CHANNEL, OURS, THEIRS])
        self.assertEqual(changed, {})

    def test_start_now_pings_campaign_channels_only(self):
        fleet = self._fleet(campaign=self.campaign)

        with self._pings() as sent:
            with patch("fleets.signals.queue_fleet_schedule_refresh"):
                fleet.activate()

        self.assertEqual(sorted(sent), [OURS, THEIRS])

    def test_the_highest_clearance_words_a_shared_channel(self):
        self.audience.discord_channel_id = OURS
        self.audience.save()
        fleet = self._fleet(campaign=self.campaign)

        with self._pings() as sent:
            fleet.notify_discord()

        # Alliance outranks coordination.
        description = sent[OURS][0]["embeds"][0]["description"]
        self.assertIn("**AUDIENCE**: A\n", description)
        self.assertEqual(len(sent[OURS]), 1)

    def _corporation(self, **fields):
        return EveCorporation.objects.create(
            corporation_id=98000001,
            name="Corp",
            alliance=EveAlliance.objects.create(
                alliance_id=99011978, name="FL33T"
            ),
            **fields,
        )

    def test_a_corporation_channel_gets_here_not_everyone(self):
        corporation = self._corporation(
            discord_guild=self.guild,
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
        )
        self._register(OTHER_CHANNEL, corporation=corporation)
        fleet = self._fleet()

        with self._pings() as sent:
            fleet.notify_discord()

        payload = sent[OTHER_CHANNEL][0]
        self.assertEqual(payload["content"], "@here")
        self.assertEqual(payload["allowed_mentions"], {"parse": ["everyone"]})

    def test_a_corporation_channel_without_its_bot_gets_nothing(self):
        corporation = self._corporation(discord_guild=self.guild)
        self._register(OTHER_CHANNEL, corporation=corporation)
        fleet = self._fleet()

        with self._pings() as sent:
            fleet.notify_discord()

        self.assertEqual(list(sent), [AUDIENCE_CHANNEL])

    def test_queries_do_not_grow_with_corporation_channels(self):
        alliance = EveAlliance.objects.create(
            alliance_id=99011978, name="FL33T"
        )
        fleet = self._fleet()

        def register(number):
            guild = DiscordGuild.objects.create(
                guild_id=800_000 + number, name=f"C{number}"
            )
            corporation = EveCorporation.objects.create(
                corporation_id=98000000 + number,
                name=f"Corp {number}",
                alliance=alliance,
                discord_guild=guild,
                discord_bot_status=EveCorporation.DISCORD_BOT_OK,
            )
            channel = DiscordChannel.objects.create(
                channel_id=500 + number,
                guild=guild,
                name="p",
                channel_type="text",
            )
            DiscordChannelForwardingRule.register(
                channel=channel,
                event=Event.FLEET_PING,
                owner=Owner.CORPORATION,
                corporation=corporation,
            )

        def count():
            with CaptureQueriesContext(connection) as queries:
                matching_rules(fleet, commander=None)
            return len(queries)

        register(1)
        one = count()
        register(2)
        register(3)
        self.assertEqual(len(matching_rules(fleet, commander=None)), 4)
        self.assertEqual(count(), one)

    def test_other_campaigns_rules_cost_no_queries(self):
        fleet = self._fleet()

        def count():
            with CaptureQueriesContext(connection) as queries:
                matching_rules(fleet, commander=None)
            return len(queries)

        one = count()
        for number in range(1, 4):
            link = CampaignDiscordLink.objects.create(
                campaign=self.campaign,
                guild_id=700_000 + number,
                fleets_channel_id=600 + number,
                linked_by=self.user,
            )
            self.assertIsNotNone(link)
        self.assertEqual(count(), one)

    def test_a_private_fleet_pings_no_registered_channel(self):
        fleet = self._fleet(invite_only=True, campaign=self.campaign)

        with self._pings() as sent:
            route_start_ping(fleet)

        self.assertEqual(sent, {})

    def test_a_paused_rule_gets_nothing(self):
        row = DiscordChannelForwardingRule.objects.get(audience=self.audience)
        row.paused_at = timezone.now()
        row.save()
        fleet = self._fleet()

        with self._pings() as sent:
            route_start_ping(fleet)

        self.assertEqual(sent, {})

    def test_delivery_is_recorded_on_the_rule(self):
        row = DiscordChannelForwardingRule.objects.get(audience=self.audience)

        with patch("discord.tasks.discord") as client:
            self.assertTrue(post_channel_ping(row.id, {"content": "x"}, ""))
            row.refresh_from_db()
            posted = row.last_posted_at
            self.assertIsNotNone(posted)
            self.assertEqual(row.last_error, "")

            client.create_message.side_effect = RuntimeError("Missing Access")
            self.assertFalse(post_channel_ping(row.id, {"content": "x"}, ""))

        row.refresh_from_db()
        self.assertEqual(row.last_error, "error")
        # A failed ping is not a post.
        self.assertEqual(row.last_posted_at, posted)

    def test_the_preview_names_who_else_gets_the_ping(self):
        self._register(OTHER_CHANNEL, Owner.ALLIANCE, campaign=self.campaign)
        fleet = EveFleet(
            type="strategic",
            status="pending",
            start_time=timezone.now(),
            audience=self.audience,
            campaign=self.campaign,
        )

        names = rule_names(fleet, commander=None, already=(AUDIENCE_CHANNEL,))

        self.assertEqual(
            names, sorted([self.guild.name, self.campaign.name, "Allies"])
        )
        self.assertFalse(DiscordPingSent.objects.exists())

    def test_the_preview_endpoint_lists_the_fleets_campaign_rules(self):
        """The form's campaign picker: the preview matches what the ping
        would reach, campaign rules included."""
        self.make_superuser()
        payload = {"type": "strategic", "audience_id": self.audience.id}

        def names(**extra):
            response = Client().post(
                "/api/fleets/ping-preview",
                data={**payload, **extra},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
            self.assertEqual(response.status_code, 200, response.content)
            return response.json()["also_posted_to"]

        self.assertNotIn(self.campaign.name, names())
        self.assertIn(self.campaign.name, names(campaign_id=self.campaign.id))
        # A campaign the fleet couldn't take previews as none.
        self.assertNotIn(self.campaign.name, names(campaign_id=987_654))

    def test_the_preview_lists_campaign_rules_for_a_tribe_groups_fleet(self):
        """A group fleet keeps the campaign picker, and the ping reaches an
        alliance campaign rule when the fleet is open to the alliance."""
        tribe = Tribe.objects.create(name="Capitals", slug="capitals")
        group = TribeGroup.objects.create(tribe=tribe, name="Dreads")
        self._register(OTHER_CHANNEL, Owner.ALLIANCE, campaign=self.campaign)
        self.make_superuser()

        def names(**extra):
            response = Client().post(
                "/api/fleets/ping-preview",
                data={
                    "type": "non_strategic",
                    "host_group_id": group.id,
                    "open_to_alliance": True,
                    **extra,
                },
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
            self.assertEqual(response.status_code, 200, response.content)
            return response.json()["also_posted_to"]

        self.assertNotIn(self.guild.name, names())
        self.assertIn(self.guild.name, names(campaign_id=self.campaign.id))

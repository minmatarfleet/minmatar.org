"""A corporation registers a channel for the fleet schedule or fleet pings
(#3556)."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.db.models import signals
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from app.testing import make_token
from audit.models import AuditEntry
from discord.models import (
    DiscordChannel,
    DiscordChannelExposure,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from eveonline.constants import (
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.helpers.corporations.discord_bot import unlink_guild
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from eveonline.tests.endpoints.test_corporation_fleet_follows import (
    BASE_URL,
    CLIENT,
    GUILD_ID,
    VIEW_CHANNEL,
    fake_discord,
)


@override_settings(DISCORD_GUILD_ID=1)
class CorporationForwardingRuleTests(TestCase):
    def setUp(self):
        super().setUp()
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        ceo = EveCharacter.objects.create(
            character_id=2001, character_name="Ceo", user=self.user
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=98838663,
            name="M-EXC",
            ceo=ceo,
            alliance=EveAlliance.objects.create(
                alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
                name="Associates",
            ),
            discord_guild=DiscordGuild.objects.create(
                guild_id=GUILD_ID, name="M-EXC"
            ),
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
        )

    def call(self, method, path="", user=None, data=None):
        kwargs = {
            "HTTP_AUTHORIZATION": f"Bearer {make_token(user or self.user)}"
        }
        if data is not None:
            kwargs["data"] = data
            kwargs["content_type"] = "application/json"
        url = f"{BASE_URL}/98838663/discord/forwarding-rules{path}"
        return getattr(Client(), method)(url, **kwargs)

    def register(self, event="fleet_schedule", channel_id="880000111", **data):
        return self.call(
            "put", f"/{event}", data={"channel_id": channel_id, **data}
        )

    @patch(CLIENT)
    def test_ceo_registers_a_channel(self, client):
        fake_discord(client)

        response = self.register(own_fleets_only=True)

        self.assertEqual(response.status_code, 200, response.content)
        row = DiscordChannelForwardingRule.objects.get()
        self.assertEqual(
            (row.owner, row.event, row.channel.channel_id),
            ("corporation", "fleet_schedule", 880000111),
        )
        self.assertTrue(row.own_fleets_only)
        self.assertEqual(row.registered_by, self.user)
        body = response.json()
        self.assertEqual(body["rules"][0]["channel_name"], "mining-pings")
        self.assertEqual(
            [c["id"] for c in body["channels"]], ["880000111", "880000222"]
        )

    @patch(CLIENT)
    def test_a_new_channel_replaces_the_old_one(self, client):
        fake_discord(client)
        self.register()

        self.register(channel_id="880000222")

        row = DiscordChannelForwardingRule.objects.get()
        self.assertEqual(row.channel.channel_id, 880000222)

    @patch(CLIENT)
    def test_each_event_is_set_and_removed_on_its_own(self, client):
        fake_discord(client)
        self.register()
        self.register("fleet_ping")

        response = self.call("delete", "/fleet_schedule")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            [r["event"] for r in response.json()["rules"]],
            ["fleet_ping"],
        )

    @patch(CLIENT)
    def test_others_may_not_see_or_change(self, client):
        fake_discord(client)
        outsider = User.objects.create(username="outsider")

        for method, path, data in (
            ("get", "", None),
            ("put", "/fleet_schedule", {"channel_id": "880000111"}),
            ("delete", "/fleet_schedule", None),
            ("put", "", {"pause_exposed": True}),
        ):
            response = self.call(method, path, outsider, data)
            self.assertEqual(response.status_code, 403, method)
        self.corporation.discord_guild.refresh_from_db()
        self.assertFalse(self.corporation.discord_guild.pause_exposed_channels)

    @patch(CLIENT)
    def test_a_director_of_another_corporation_may_not_act_here(self, client):
        fake_discord(client)
        self.register()
        other_user = User.objects.create(username="other-director")
        other = EveCharacter.objects.create(
            character_id=2099, character_name="Other", user=other_user
        )
        EveCorporation.objects.create(
            corporation_id=98000042,
            name="Elsewhere",
            ceo=other,
            alliance=self.corporation.alliance,
        ).directors.add(other)

        for method, path, data in (
            ("get", "", None),
            ("put", "/fleet_ping", {"channel_id": "880000111"}),
            ("delete", "/fleet_schedule", None),
            ("put", "", {"pause_exposed": True}),
        ):
            response = self.call(method, path, other_user, data)
            self.assertEqual(response.status_code, 403, (method, path))
        self.assertEqual(DiscordChannelForwardingRule.objects.count(), 1)

    @patch(CLIENT)
    def test_a_director_may_pause(self, client):
        fake_discord(client)
        director_user = User.objects.create(username="director")
        director = EveCharacter.objects.create(
            character_id=2002, character_name="Dir", user=director_user
        )
        self.corporation.directors.add(director)

        response = self.call("put", "", director_user, {"pause_exposed": True})

        self.assertEqual(response.status_code, 200, response.content)
        self.corporation.discord_guild.refresh_from_db()
        self.assertTrue(self.corporation.discord_guild.pause_exposed_channels)

    @patch(CLIENT)
    def test_nothing_is_registered_while_the_bot_is_not_connected(
        self, client
    ):
        fake_discord(client)
        for status in (
            EveCorporation.DISCORD_BOT_PENDING,
            EveCorporation.DISCORD_BOT_NO_PERMISSION,
            EveCorporation.DISCORD_BOT_REMOVED,
        ):
            EveCorporation.objects.filter(pk=self.corporation.pk).update(
                discord_bot_status=status
            )
            response = self.register()
            self.assertEqual(
                response.status_code, 400, (status, response.content)
            )
            self.assertIn("not_connected", response.content.decode())
        self.assertFalse(DiscordChannelForwardingRule.objects.exists())

    @patch(CLIENT)
    def test_a_channel_the_bot_cannot_post_in_is_refused(self, client):
        fake_discord(client, everyone=VIEW_CHANNEL)

        response = self.register()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "cant_post")
        self.assertFalse(DiscordChannelForwardingRule.objects.exists())

    @patch(CLIENT)
    def test_only_schedule_and_pings_and_real_channels(self, client):
        fake_discord(client)

        self.assertEqual(self.register("intel").status_code, 404)
        self.assertEqual(
            self.register(channel_id="1").json()["detail"], "unknown_channel"
        )
        self.corporation.alliance = None
        self.corporation.save()
        # Its CEO's role no longer counts (#3774); a superuser gets this far.
        self.assertEqual(self.register().status_code, 403)
        self.user.is_superuser = True
        self.user.save()
        self.assertEqual(self.register().json()["detail"], "not_eligible")

    @patch(CLIENT)
    def test_flagged_viewers_show_and_the_pause_applies_at_once(self, client):
        fake_discord(client)
        self.register()
        DiscordChannelExposure.objects.create(
            guild=self.corporation.discord_guild,
            channel_id=880000111,
            discord_id=7,
            username="stranger",
            reason="not_linked",
        )
        self.corporation.alliance.alliance_id = MINMATAR_FLEET_ALLIANCE_ID
        self.corporation.alliance.save()

        body = self.call("put", data={"pause_exposed": True}).json()

        row = body["rules"][0]
        self.assertEqual(row["exposed"][0]["username"], "stranger")
        self.assertEqual(row["paused_reason"], "exposed")
        self.assertTrue(body["pause_exposed"])

        body = self.call("put", data={"pause_exposed": False}).json()
        self.assertEqual(body["rules"][0]["paused_reason"], "")

    @patch(CLIENT)
    def test_registering_checks_who_can_see_the_channel(self, client):
        fake_discord(client)

        with patch(
            "discord.tasks.check_guild_exposure.apply_async"
        ) as queued, self.captureOnCommitCallbacks(execute=True):
            self.register()

        self.assertEqual(
            queued.call_args.kwargs["args"],
            (self.corporation.discord_guild.pk,),
        )

    @patch(CLIENT)
    def test_disconnecting_the_bot_removes_the_channels(self, client):
        fake_discord(client)
        self.register()

        unlink_guild(self.corporation)

        self.assertFalse(DiscordChannelForwardingRule.objects.exists())

    @patch(CLIENT)
    def test_queries_do_not_grow_with_rules(self, client):
        fake_discord(client)
        self.register()

        def count():
            with CaptureQueriesContext(connection) as queries:
                self.call("get")
            return len(queries)

        one = count()
        self.register("fleet_ping", "880000222")
        self.assertEqual(count(), one)

    def lines(self):
        return list(
            AuditEntry.objects.filter(
                screen="corporation_settings", corporation_id=98838663
            )
            .order_by("pk")
            .values_list("user__pk", "summary")
        )

    @patch(CLIENT)
    def test_registering_a_channel_is_in_the_settings_log(self, client):
        fake_discord(client)

        self.register()
        self.register()
        self.register(channel_id="880000222")
        self.register(channel_id="880000222", own_fleets_only=True)
        self.register(channel_id="1")

        self.assertEqual(
            self.lines(),
            [
                (self.user.pk, f"M-EXC: fleet schedule {change}")
                for change in (
                    "off -> #mining-pings",
                    "#mining-pings -> #news",
                    "#news -> #news (own fleets only)",
                )
            ],
        )

    @patch(CLIENT)
    def test_removing_a_channel_is_in_the_settings_log(self, client):
        fake_discord(client)
        self.register("fleet_ping")

        self.call("delete", "/fleet_ping")
        self.call("delete", "/fleet_ping")

        self.assertEqual(
            self.lines()[1:],
            [(self.user.pk, "M-EXC: fleet pings #mining-pings -> off")],
        )

    @patch(CLIENT)
    def test_switching_the_pause_is_in_the_settings_log(self, client):
        fake_discord(client)

        self.call("put", data={"pause_exposed": False})
        self.call("put", data={"pause_exposed": True})
        self.call("put", data={"pause_exposed": True})
        self.call("put", data={"pause_exposed": False})

        self.assertEqual(
            self.lines(),
            [
                (self.user.pk, f"M-EXC: pause on outside viewers {change}")
                for change in ("off -> on", "on -> off")
            ],
        )

    @patch(CLIENT)
    def test_moving_to_a_channel_of_the_same_name_is_logged(self, client):
        fake_discord(client)
        self.register()
        DiscordChannel.objects.filter(channel_id=880000111).update(name="news")

        self.register(channel_id="880000222")

        self.assertEqual(
            self.lines()[1:],
            [(self.user.pk, "M-EXC: fleet schedule #news -> #news")],
        )

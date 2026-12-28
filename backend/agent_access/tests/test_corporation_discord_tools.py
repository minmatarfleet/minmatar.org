"""A corporation's Discord through the pilot MCP (#4102): its leaders read the
connection and who is missing, and send invites once they approve them."""

from datetime import timedelta
from unittest import mock

from django.utils import timezone

from agent_access.refusals import FITTING_VALUE, ONE_TARGET
from agent_access.tests.test_corporation_tools import (
    CORP,
    OTHER,
    CorporationCase,
)
from agent_access.tests.pilot_helpers import BUILD
from discord.guild_members import save_member_snapshot
from discord.models import DiscordGuild, DiscordUser
from eveonline.helpers.corporations.discord_member_invites import SendResult
from eveonline.models import (
    CorporationDiscordInvite,
    EveAlliance,
    EveCharacter,
    EveCorporation,
)
from notifications.models import NotificationChannel, NotificationPreference
from notifications.types.corporations import DISCORD_INVITE_KEY

READ = "get_corporation_discord"
INVITE = "invite_to_corporation_discord"
ENQUEUE = "notifications.service._enqueue_delivery"
# Discord ids are bigger than a JSON number holds exactly.
SNOWFLAKE = 1_100_000_000_000_000_001


class DiscordCase(CorporationCase):
    """`self.corp` has a Discord server with its CEO and director on it;
    `alice` isn't, and `bob` has linked no Discord."""

    def setUp(self):
        super().setUp()
        mock.patch(ENQUEUE).start()
        self.guild = DiscordGuild.objects.create(
            guild_id=SNOWFLAKE, name="Den"
        )
        EveCorporation.objects.filter(corporation_id=CORP).update(
            discord_guild=self.guild,
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
        )
        self.link(self.ceo, 900)
        self.link(self.director, 901)
        self.alice = self.pilot_of("Alice", 9401, discord=902)
        self.bob = self.pilot_of("Bob", 9402)
        self.on_server(900, 901)
        self.as_user(self.ceo)

    def link(self, user, discord_id):
        DiscordUser.objects.create(
            id=discord_id, discord_tag=user.username, user=user
        )

    def pilot_of(self, name, character_id, discord=None):
        user = self.member(name.lower())
        self.main_in(user, character_id, CORP)
        EveCharacter.objects.filter(character_id=character_id).update(
            character_name=name
        )
        if discord:
            self.link(user, discord)
        return user

    def on_server(self, *discord_ids):
        save_member_snapshot(
            self.guild, [{"user": {"id": str(i)}} for i in discord_ids]
        )

    def read(self, section=None):
        args = {"corporation_id": CORP}
        if section:
            args["section"] = section
        data, result = self.result(READ, **args)
        self.assertFalse(result["isError"], result)
        return data["data"]

    def invite(self, pilots="Alice", **more):
        return self.args("invite", pilots=pilots, **more)

    def invited(self):
        return list(
            CorporationDiscordInvite.objects.values_list("user_id", flat=True)
        )

    def approved(self, request, user=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.approve(request, user or self.ceo)


class ReadTest(DiscordCase):
    def test_the_connection_without_links_roles_or_ids(self):
        EveCorporation.objects.filter(corporation_id=CORP).update(
            discord_invite_url="https://discord.gg/secret"
        )
        data = self.read()
        self.assertEqual(
            (True, "Den"), (data["connected"], data["server_name"])
        )
        self.assertNotIn("discord.gg", str(data))
        self.assertNotIn(str(SNOWFLAKE)[:12], str(data))
        self.assertNotIn("role_sync", data)

    def test_who_is_missing(self):
        data = self.read("missing")
        self.assertEqual(["Alice"], [p["name"] for p in data["missing"]])
        self.assertEqual(["Bob"], [p["name"] for p in data["without_discord"]])

    def test_a_director_reads_it(self):
        self.as_user(self.director)
        self.assertEqual("ready", self.read("missing")["state"])

    def test_another_pilot_is_not_offered_it(self):
        self.not_offered(self.alice, READ, corporation_id=CORP)
        self.not_offered(self.alice, INVITE, **self.invite())

    def test_a_leader_of_another_corporation_is_refused(self):
        _, result = self.result(READ, corporation_id=OTHER, section="missing")
        self.assertTrue(result["isError"], result)

    def test_an_associate_corporations_ceo_reads_and_invites(self):
        build, _ = EveAlliance.objects.get_or_create(
            alliance_id=BUILD, defaults={"name": "Associates"}
        )
        EveCorporation.objects.filter(corporation_id=CORP).update(
            alliance=build
        )
        self.assertEqual("ready", self.read("missing")["state"])
        self.file(INVITE, **self.invite())


class InviteTest(DiscordCase):
    def test_nothing_is_sent_until_the_ceo_approves(self):
        request = self.file(INVITE, **self.invite(note="Come say hi"))
        self.assertEqual([], self.invited())
        self.assertIn("Alice", request.changes.get().new)
        self.assertIn("Come say hi", request.changes.get().new)
        self.assertEqual(404, self.approved(request, self.director))
        self.assertEqual(200, self.approved(request))
        self.assertEqual([self.alice.pk], self.invited())
        self.assertEqual(
            "Come say hi", CorporationDiscordInvite.objects.get().note
        )

    def test_someone_who_joined_meanwhile_stops_the_send(self):
        request = self.file(INVITE, **self.invite())
        self.on_server(900, 901, 902)
        self.assertNotEqual(200, self.approved(request))
        self.assertEqual([], self.invited())

    def test_no_discord_linked(self):
        text = self.refused(FITTING_VALUE, INVITE, **self.invite("Bob"))
        self.assertIn("no Discord", text)

    def test_on_the_server_or_not_a_member(self):
        text = self.refused(FITTING_VALUE, INVITE, **self.invite("Nobody"))
        self.assertIn("on the server already", text)

    def test_a_name_that_fits_two(self):
        self.pilot_of("Alicia", 9403, discord=903)
        self.refused(ONE_TARGET, INVITE, **self.invite("Ali"))

    def test_invited_in_the_last_week(self):
        row = CorporationDiscordInvite.objects.create(
            corporation=self.corp, user=self.alice, sent_by=self.ceo
        )
        CorporationDiscordInvite.objects.filter(pk=row.pk).update(
            created_at=timezone.now() - timedelta(days=2)
        )
        text = self.refused(FITTING_VALUE, INVITE, **self.invite())
        self.assertIn("7 days", text)

    def test_invite_messages_switched_off(self):
        NotificationPreference.objects.create(
            user=self.alice,
            notification_type=DISCORD_INVITE_KEY,
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        text = self.refused(FITTING_VALUE, INVITE, **self.invite())
        self.assertIn("messages off", text)

    def test_a_note_mentions_nobody(self):
        text = self.refused(
            FITTING_VALUE, INVITE, **self.invite(note="hey @everyone")
        )
        self.assertIn("mention", text)

    def test_not_connected(self):
        EveCorporation.objects.filter(corporation_id=CORP).update(
            discord_bot_status=""
        )
        text = self.refused(FITTING_VALUE, INVITE, **self.invite())
        self.assertIn("isn't connected", text)

    def test_the_member_list_cannot_be_read(self):
        DiscordGuild.objects.filter(pk=self.guild.pk).update(
            member_list_read_at=timezone.now() - timedelta(days=30)
        )
        text = self.refused(FITTING_VALUE, INVITE, **self.invite())
        self.assertIn("member list", text)

    def test_a_name_can_be_given_by_its_number(self):
        self.file(INVITE, **self.invite(str(self.alice.pk)))

    def test_more_than_fifty_at_once(self):
        names = ", ".join(f"P{i}" for i in range(51))
        text = self.refused(FITTING_VALUE, INVITE, **self.invite(names))
        self.assertIn("1 to 50", text)

    def test_two_long_lists_are_two_asks(self):
        names = [f"A Very Long Pilot Name {i:02d}" for i in range(12)]
        for i, name in enumerate(names):
            self.pilot_of(name, 9500 + i, discord=1000 + i)
        first = self.file(INVITE, **self.invite(", ".join(names[:11])))
        second = self.file(INVITE, **self.invite(", ".join(names[1:])))
        self.assertNotEqual(
            first.changes.get().title, second.changes.get().title
        )

    def test_nothing_sent_is_not_reported_as_invited(self):
        request = self.file(INVITE, **self.invite())
        with mock.patch(
            "eveonline.endpoints.corporations."
            "post_corporation_discord_invites.send_invites",
            return_value=SendResult(sent=[], skipped={}),
        ):
            self.assertNotEqual(200, self.approved(request))

    def test_an_exact_name_on_the_server_is_not_swapped_for_another(self):
        self.pilot_of("Al", 9404, discord=904)
        self.on_server(900, 901, 904)
        text = self.refused(FITTING_VALUE, INVITE, **self.invite("al"))
        self.assertIn("Al is on the server already", text)

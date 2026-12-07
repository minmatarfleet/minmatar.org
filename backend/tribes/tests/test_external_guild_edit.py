"""Bind a tribe group to a secondary Discord server from the site (#3001)."""

import json
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.test import Client, TestCase

from audit.models import AuditEntry
from discord.models import DiscordGuild
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncFeatures,
)
from eveonline.models import EveCorporation
from tribes.helpers.external_guild import reconcile_external_guilds
from tribes.models import (
    Tribe,
    TribeGroupChief,
    TribeExternalGuild,
    TribeExternalGuildSeat,
    TribeGroup,
)
from tribes.tests.test_chief_volunteers import (  # noqa: F401  # pylint: disable=unused-import
    _auth,
    _pilot,
    setUpModule,
)

KICK_MEMBERS = str(1 << 1)
MENTION_EVERYONE = str(1 << 17)
MANAGE_ROLES = str(1 << 28)
ROLES = [
    {"id": "9500001", "name": "@everyone", "position": 0},
    {"id": "601", "name": "Minmatar Fleet Alliance", "position": 2},
    {"id": "602", "name": "Bot role", "managed": True, "position": 4},
    {
        "id": "603",
        "name": "Moderators",
        "position": 3,
        "permissions": KICK_MEMBERS,
    },
    {"id": "604", "name": "Above the bot", "position": 11},
    {
        "id": "605",
        "name": "Pingers",
        "position": 1,
        "permissions": MENTION_EVERYONE,
    },
    {
        "id": "700",
        "name": "MF Bot",
        "managed": True,
        "position": 10,
        "permissions": MANAGE_ROLES,
    },
]


class ExternalGuildEditTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        people_team = Group.objects.create(name="People Team")
        clear_feature_cache()
        SyncFeatures().handle()
        clear_feature_cache()
        self.people = _pilot("people", 97001, "People Pilot")
        self.people.groups.add(people_team)
        self.chief = _pilot("chief", 97002, "Group Chief")
        self.pilot = _pilot("plain", 97003, "Plain Pilot")
        clear_feature_cache()
        self.tribe = Tribe.objects.create(
            name="Pulse",
            slug="pulse-ext",
            group=Group.objects.create(name="Pulse"),
            chief=self.chief,
        )
        self.group = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Fishermen",
            code="pulse-ext.fishermen",
            group=Group.objects.create(name="Fishermen"),
        )
        self.guild = DiscordGuild.objects.create(
            guild_id=9500001, name="Fishermen"
        )
        self.other_guild = DiscordGuild.objects.create(
            guild_id=9700001, name="Other"
        )
        self.primary = DiscordGuild.objects.filter(is_primary=True).first()
        if self.primary is None:
            self.primary = DiscordGuild.objects.create(
                guild_id=9100001, name="Minmatar", is_primary=True
            )
        client = patch(
            "tribes.helpers.external_guild_edit.RequestDiscordClient"
        )
        self.discord = client.start()
        guild_client = self.discord.for_guild.return_value
        guild_client.get_roles.return_value = ROLES
        guild_client.get_current_user.return_value = {"id": "1"}
        guild_client.get_user.return_value = {"roles": ["700"]}
        guild_client.get_guild_channels.return_value = [
            {"id": 801, "name": "info-fl33t", "type": "text"},
            {"id": 802, "name": "Comms", "type": "voice"},
        ]
        self.addCleanup(client.stop)
        self.url = f"/api/tribes/groups/{self.group.pk}/external-guild"

    def _put(self, user, **body):
        body = {"guild_id": "9500001", "member_role_id": "601", **body}
        return self.client.put(
            self.url,
            data=json.dumps(body),
            content_type="application/json",
            **_auth(user),
        )

    def test_people_team_binds_the_group(self):
        # The People Team pilot doesn't lead the group or the tribe.
        response = self._put(self.people, alert_channel_id="801")
        self.assertEqual(response.status_code, 200, response.content)
        binding = response.json()["binding"]
        self.assertEqual(
            (
                binding["guild_name"],
                binding["member_role_id"],
                binding["alert_channel_name"],
                binding["is_active"],
            ),
            ("Fishermen", "601", "info-fl33t", True),
        )
        stored = TribeExternalGuild.objects.get(tribe_group=self.group)
        self.assertEqual(
            (stored.member_role_id, stored.alert_channel_id), (601, 801)
        )

    def test_options_list_roles_without_everyone_or_managed_and_text_channels(
        self,
    ):
        body = self.client.get(
            f"{self.url}/options?guild_id=9500001", **_auth(self.people)
        ).json()
        self.assertEqual(
            body["roles"], [{"id": "601", "name": "Minmatar Fleet Alliance"}]
        )
        self.assertEqual(
            body["channels"], [{"id": "801", "name": "info-fl33t"}]
        )

    def test_a_chief_sees_the_binding_but_cannot_change_it(self):
        TribeExternalGuild.objects.create(
            tribe_group=self.group, guild=self.guild, member_role_id=601
        )
        body = self.client.get(self.url, **_auth(self.chief)).json()
        self.assertFalse(body["can_edit"])
        self.assertEqual(body["guilds"], [])
        self.assertEqual(body["binding"]["guild_name"], "Fishermen")
        self.assertEqual(self._put(self.chief).status_code, 403)

    def test_plain_pilots_are_refused(self):
        self.assertEqual(
            self.client.get(self.url, **_auth(self.pilot)).status_code, 403
        )

    def test_bad_choices_are_refused(self):
        bound = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Others",
            code="pulse-ext.others",
            group=Group.objects.create(name="Others"),
        )
        TribeExternalGuild.objects.create(
            tribe_group=bound, guild=self.other_guild, member_role_id=1
        )
        corp_guild = DiscordGuild.objects.create(guild_id=9800001, name="Corp")
        EveCorporation.objects.create(
            corporation_id=98700001, name="Corp", discord_guild=corp_guild
        )
        tribe_guild = DiscordGuild.objects.create(
            guild_id=9800002, name="Tribe"
        )
        Tribe.objects.create(
            name="Other tribe",
            slug="other-tribe-ext",
            group=Group.objects.create(name="Other tribe"),
            discord_guild=tribe_guild,
        )
        cases = {
            "the alliance's own server": {
                "guild_id": str(self.primary.guild_id)
            },
            "bound to another group": {"guild_id": "9700001"},
            "a role not on the server": {"member_role_id": "999"},
            "a managed role": {"member_role_id": "602"},
            "a role with moderation rights": {"member_role_id": "603"},
            "a role above the bot's": {"member_role_id": "604"},
            "a role that can ping everyone": {"member_role_id": "605"},
            "a corporation's own server": {"guild_id": "9800001"},
            "a tribe's own server": {"guild_id": "9800002"},
            "a channel not on the server": {"alert_channel_id": "999"},
        }
        for name, body in cases.items():
            with self.subTest(name):
                response = self._put(self.people, **body)
                self.assertEqual(response.status_code, 400)
        self.assertFalse(
            TribeExternalGuild.objects.filter(tribe_group=self.group).exists()
        )

    def _seat(self, binding, **fields):
        return TribeExternalGuildSeat.objects.create(
            binding=binding,
            user=self.pilot,
            discord_user_id=123,
            status=TribeExternalGuildSeat.STATUS_PRESENT,
            **fields,
        )

    def test_moving_server_leaves_everyone_on_the_old_one(self):
        binding = TribeExternalGuild.objects.create(
            tribe_group=self.group, guild=self.other_guild, member_role_id=1
        )
        seat = self._seat(binding, invited=True)
        with patch(
            "tribes.helpers.external_guild.client_for_binding"
        ) as old_server:
            response = self._put(self.people)
        self.assertEqual(response.status_code, 200, response.content)
        old_server.assert_not_called()
        seat.refresh_from_db()
        self.assertEqual(
            (seat.status, seat.invited),
            (TribeExternalGuildSeat.STATUS_REMOVED, False),
        )

    def test_a_new_role_keeps_the_seats(self):
        binding = TribeExternalGuild.objects.create(
            tribe_group=self.group, guild=self.guild, member_role_id=1
        )
        seat = self._seat(binding, invited=True)
        self.assertEqual(self._put(self.people).status_code, 200)
        seat.refresh_from_db()
        self.assertEqual(
            (seat.status, seat.invited),
            (TribeExternalGuildSeat.STATUS_PRESENT, True),
        )

    def test_a_binding_the_bot_has_left_can_be_switched_off(self):
        TribeExternalGuild.objects.create(
            tribe_group=self.group,
            guild=self.other_guild,
            member_role_id=1,
            alert_channel_id=55,
        )
        guild_client = self.discord.for_guild.return_value
        guild_client.get_roles.side_effect = RuntimeError("bot left")
        guild_client.get_guild_channels.side_effect = RuntimeError("bot left")
        response = self._put(
            self.people,
            guild_id="9700001",
            member_role_id="1",
            alert_channel_id="55",
            is_active=False,
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()["binding"]["is_active"])

    def test_saving_is_audited(self):
        self._put(self.people)
        self.assertTrue(
            AuditEntry.objects.filter(
                user=self.people,
                summary__startswith="Set the Discord server of Pulse / Fishermen",
            ).exists()
        )

    def test_chiefs_read_the_role_and_channel_by_name(self):
        self._put(self.people, alert_channel_id="801")
        binding = self.client.get(self.url, **_auth(self.chief)).json()[
            "binding"
        ]
        self.assertEqual(
            (binding["member_role_name"], binding["alert_channel_name"]),
            ("Minmatar Fleet Alliance", "info-fl33t"),
        )

    def test_refused_callers(self):
        other = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Others",
            code="pulse-ext.others",
            group=Group.objects.create(name="Others"),
        )
        other_chief = _pilot("otherchief", 97004, "Other Chief")
        TribeGroupChief.objects.create(
            tribe_group=other, region="EU", user=other_chief
        )
        options = f"{self.url}/options?guild_id=9500001"
        for name, user, method, url, status in (
            ("pilot PUT", self.pilot, "put", self.url, 403),
            ("pilot options", self.pilot, "get", options, 403),
            ("chief options", self.chief, "get", options, 403),
            ("chief of another group", other_chief, "get", self.url, 403),
        ):
            with self.subTest(name):
                if method == "put":
                    response = self._put(user)
                else:
                    response = self.client.get(url, **_auth(user))
                self.assertEqual(response.status_code, status)
        self.assertFalse(TribeExternalGuild.objects.exists())

    def test_unknown_group_and_bad_ids(self):
        unknown = "/api/tribes/groups/999999/external-guild"
        self.assertEqual(
            self.client.get(unknown, **_auth(self.people)).status_code, 404
        )
        response = self.client.get(
            f"{self.url}/options?guild_id=abc", **_auth(self.people)
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self._put(self.people, guild_id="abc").status_code, 400
        )

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_switching_off_touches_nobody(self, client_for_binding):
        binding = TribeExternalGuild.objects.create(
            tribe_group=self.group,
            guild=self.guild,
            member_role_id=601,
        )
        seat = self._seat(binding, invited=True)
        response = self._put(self.people, is_active=False)
        self.assertEqual(response.status_code, 200, response.content)
        reconcile_external_guilds()
        client_for_binding.assert_not_called()
        seat.refresh_from_db()
        self.assertEqual(seat.status, TribeExternalGuildSeat.STATUS_PRESENT)

"""Corporation and tribe Discord role mappings.

The reconciler adds and removes mapped roles for linked accounts. It does
not kick, and it does not touch the alliance Discord or a Fishermen server.
"""

from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.db.models import signals
from django.test import Client
from django.utils import timezone
from requests import HTTPError

from app.test import TestCase
from app.testing import make_token
from discord.channels import admin_picker_guilds
from discord.guild_roles import (
    ADMINISTRATOR,
    CORPORATION_STATES,
    MANAGE_ROLES,
    TRIBE_STATES,
    MappingError,
    install_block_reason,
    qualifying_user_ids,
    reconcile_guild_role_mappings,
    replace_role_mappings,
    snapshot_guild_roles,
)
from discord.models import DiscordGuild, DiscordRoleMapping, DiscordUser
from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from eveonline.tests.member_alliance import member_alliance
from groups.helpers import CORPORATION_GROUP_SUFFIXES
from groups.models import EveCorporationGroup
from tribes.models import (
    Tribe,
    TribeExternalGuild,
    TribeGroup,
    TribeGroupMembership,
)
from tribes.signals import tribe_group_membership_post_save

CLIENT = "discord.guild_roles.DiscordClient"
ROLE_MEMBER = 9001
ROLE_DIRECTOR = 9002
ROLE_OTHER = 9003


def http_error(code: int) -> HTTPError:
    response = MagicMock(status_code=403)
    response.json.return_value = {"code": code}
    return HTTPError(response=response)


def member(discord_id, roles, bot=False, nick=None):
    return {
        "user": {"id": str(discord_id), "bot": bot},
        "roles": [str(role_id) for role_id in roles],
        "nick": nick,
    }


def role(role_id, name, position, permissions=0, managed=False):
    return {
        "id": str(role_id),
        "name": name,
        "position": position,
        "permissions": str(permissions),
        "managed": managed,
    }


class GuildRoleFixture(TestCase):
    def setUp(self):
        super().setUp()
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        signals.post_save.disconnect(
            sender=TribeGroupMembership,
            dispatch_uid="tribe_group_membership_post_save",
        )
        self.guild = DiscordGuild.objects.create(
            guild_id=4242,
            name="Rattini",
            is_active=True,
            can_manage_roles=True,
        )
        self.ceo = EveCharacter.objects.create(
            character_id=2001,
            character_name="Ceo",
            user=self.user,
            corporation_id=98726134,
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=98726134,
            name="Rattini Tribe",
            alliance=member_alliance(),
            ceo=self.ceo,
            discord_guild=self.guild,
        )
        self.corporation.discord_bot_status = "ok"
        self.corporation.save()

    def tearDown(self):
        # Later tests in this process still write membership history and seats.
        signals.post_save.connect(
            tribe_group_membership_post_save,
            sender=TribeGroupMembership,
            dispatch_uid="tribe_group_membership_post_save",
        )
        super().tearDown()

    def map(self, state, role_id):
        return DiscordRoleMapping.objects.create(
            guild=self.guild, state=state, role_id=role_id
        )


class QualifyingUsersTestCase(GuildRoleFixture):
    def test_corporation_states_use_stored_sets(self):
        director = EveCharacter.objects.create(
            character_id=2002,
            character_name="Dir",
            user=User.objects.create(username="dir"),
            corporation_id=self.corporation.corporation_id,
        )
        recruiter = EveCharacter.objects.create(
            character_id=2003,
            character_name="Rec",
            user=User.objects.create(username="rec"),
            corporation_id=1,
        )
        steward = EveCharacter.objects.create(
            character_id=2004,
            character_name="Struct",
            user=User.objects.create(username="struct"),
            corporation_id=1,
        )
        alliance = EveCharacter.objects.create(
            character_id=2005,
            character_name="Ally",
            user=User.objects.create(username="ally"),
            corporation_id=1,
            alliance_id=next(iter(FL33T_MEMBER_ALLIANCE_IDS)),
        )
        outsider = EveCharacter.objects.create(
            character_id=2006,
            character_name="Out",
            user=User.objects.create(username="out"),
            corporation_id=1,
            alliance_id=1,
        )
        self.corporation.directors.add(director)
        self.corporation.recruiters.add(recruiter)
        self.corporation.stewards.add(steward)

        qualified = qualifying_user_ids(
            "corporation", self.corporation, set(CORPORATION_STATES)
        )
        self.assertIn(self.user.id, qualified["member"])
        self.assertIn(director.user_id, qualified["member"])
        self.assertNotIn(outsider.user_id, qualified["member"])
        self.assertEqual({director.user_id}, qualified["director"])
        self.assertEqual({recruiter.user_id}, qualified["recruiter"])
        self.assertEqual({steward.user_id}, qualified["structure_manager"])
        self.assertIn(alliance.user_id, qualified["alliance_member"])
        self.assertNotIn(outsider.user_id, qualified["alliance_member"])

    def test_tribe_member_is_an_active_group_membership(self):
        tribe = Tribe.objects.create(name="Pulse", slug="pulse-q")
        tribe.discord_guild = self.guild
        tribe.save()
        self.corporation.discord_guild = None
        self.corporation.discord_bot_status = ""
        self.corporation.save()
        group = TribeGroup.objects.create(
            tribe=tribe, name="Miners", code="pulse.miners-q"
        )
        active = User.objects.create(username="active")
        pending = User.objects.create(username="pending")
        TribeGroupMembership.objects.create(
            user=active,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        TribeGroupMembership.objects.create(
            user=pending,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_PENDING,
        )
        qualified = qualifying_user_ids("tribe", tribe, set(TRIBE_STATES))
        self.assertEqual({active.id}, qualified["member"])
        self.assertNotIn("director", qualified)

    def test_structure_manager_does_not_rename_the_alliance_role(self):
        self.assertIn(" Gunner", CORPORATION_GROUP_SUFFIXES.values())
        self.assertEqual("gunner", EveCorporationGroup.GROUP_TYPE_GUNNER)
        self.assertTrue(hasattr(EveCorporation, "stewards"))


class ReconcileRolesTestCase(GuildRoleFixture):
    def setUp(self):
        super().setUp()
        self.map("member", ROLE_MEMBER)
        self.map("director", ROLE_DIRECTOR)
        self.discord_user = DiscordUser.objects.create(
            id=555, discord_tag="pilot", user=self.user
        )

    @patch(CLIENT)
    def test_linked_member_gains_and_loses_only_mapped_roles(self, client_cls):
        client = client_cls.for_guild.return_value
        stranger = 777
        client.get_members.return_value = [
            member(555, [ROLE_DIRECTOR, ROLE_OTHER]),
            member(stranger, [ROLE_MEMBER]),
            member(1, [ROLE_MEMBER], bot=True),
        ]
        reconcile_guild_role_mappings(self.guild.pk)
        client_cls.assert_not_called()
        client_cls.for_guild.assert_called_once_with(4242)
        client.add_user_role.assert_called_once_with(555, ROLE_MEMBER)
        client.remove_user_role.assert_called_once_with(555, ROLE_DIRECTOR)
        client.kick_guild_member.assert_not_called()
        client.leave_guild.assert_not_called()

    @patch(CLIENT)
    def test_primary_and_fishermen_guilds_are_not_synced(self, client_cls):
        self.guild.is_primary = True
        self.guild.save()
        reconcile_guild_role_mappings(self.guild.pk)
        client_cls.for_guild.assert_not_called()

        self.guild.is_primary = False
        self.guild.save()
        group = TribeGroup.objects.create(
            tribe=Tribe.objects.create(name="Pulse", slug="pulse-f"),
            name="Fishermen",
            code="pulse.fishermen-f",
        )
        TribeExternalGuild.objects.create(
            tribe_group=group, guild=self.guild, member_role_id=1
        )
        reconcile_guild_role_mappings(self.guild.pk)
        client_cls.for_guild.assert_not_called()

    @patch(CLIENT)
    def test_missing_permission_stops_the_guild(self, client_cls):
        client = client_cls.for_guild.return_value
        client.get_members.side_effect = http_error(50013)
        reconcile_guild_role_mappings(self.guild.pk)
        self.guild.refresh_from_db()
        self.assertFalse(self.guild.can_manage_roles)
        self.assertIsNotNone(self.guild.roles_checked_at)
        client.add_user_role.assert_not_called()


class ReconcileNicknamesTestCase(GuildRoleFixture):
    def setUp(self):
        super().setUp()
        self.map("member", ROLE_MEMBER)
        self.corporation.ticker = "RAT"
        self.corporation.save()
        EvePlayer.objects.create(
            user=self.user, primary_character=self.ceo, nickname="ceo"
        )
        DiscordUser.objects.create(id=555, discord_tag="pilot", user=self.user)

    @patch(CLIENT)
    def test_linked_member_gets_ticker_and_main_name(self, client_cls):
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [
            member(555, [ROLE_MEMBER], nick="discordname"),
            member(777, [], nick="stranger"),
        ]
        reconcile_guild_role_mappings(self.guild.pk)
        client.update_user.assert_called_once_with(555, "[RAT] Ceo")

    @patch(CLIENT)
    def test_matching_nickname_is_left_alone(self, client_cls):
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [
            member(555, [ROLE_MEMBER], nick="[RAT] Ceo"),
        ]
        reconcile_guild_role_mappings(self.guild.pk)
        client.update_user.assert_not_called()

    @patch(CLIENT)
    def test_no_main_means_no_rename(self, client_cls):
        EvePlayer.objects.filter(user=self.user).delete()
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [member(555, [ROLE_MEMBER])]
        reconcile_guild_role_mappings(self.guild.pk)
        client.update_user.assert_not_called()

    @patch(CLIENT)
    def test_denied_nickname_keeps_roles_and_the_guild(self, client_cls):
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [member(555, [])]
        client.update_user.side_effect = http_error(50013)
        reconcile_guild_role_mappings(self.guild.pk)
        client.add_user_role.assert_called_once_with(555, ROLE_MEMBER)
        self.guild.refresh_from_db()
        self.assertTrue(self.guild.can_manage_roles)

    @patch(CLIENT)
    def test_stops_renaming_after_repeated_denials(self, client_cls):
        client = client_cls.for_guild.return_value
        members = [member(555, [ROLE_MEMBER])]
        for index in range(5):
            other = User.objects.create(username=f"pilot{index}")
            character = EveCharacter.objects.create(
                character_id=3000 + index,
                character_name=f"Pilot {index}",
                user=other,
                corporation_id=98726134,
            )
            EvePlayer.objects.create(
                user=other, primary_character=character, nickname=f"p{index}"
            )
            DiscordUser.objects.create(
                id=600 + index, discord_tag=f"p{index}", user=other
            )
            members.append(member(600 + index, [ROLE_MEMBER]))
        client.get_members.return_value = members
        client.update_user.side_effect = http_error(50013)
        reconcile_guild_role_mappings(self.guild.pk)
        self.assertEqual(3, client.update_user.call_count)


class InstallBlockTestCase(GuildRoleFixture):
    def test_refuses_before_a_code_would_be_exchanged(self):
        self.assertEqual("missing_guild", install_block_reason(None))
        self.assertEqual("missing_guild", install_block_reason("nope"))
        with self.settings(DISCORD_GUILD_ID=4242):
            self.assertEqual(
                "alliance_server",
                install_block_reason(
                    4242, corporation_id=self.corporation.corporation_id
                ),
            )
        self.guild.is_primary = True
        self.guild.save()
        self.assertEqual("alliance_server", install_block_reason(4242))

    def test_refuses_a_server_someone_else_owns(self):
        other = EveCorporation.objects.create(corporation_id=42, name="Other")
        self.assertEqual(
            "guild_taken",
            install_block_reason(4242, corporation_id=other.corporation_id),
        )
        self.assertIsNone(
            install_block_reason(
                4242, corporation_id=self.corporation.corporation_id
            )
        )
        self.corporation.discord_guild = None
        self.corporation.save()
        tribe = Tribe.objects.create(
            name="Caps", slug="caps", discord_guild=self.guild
        )
        self.assertEqual(
            "guild_taken", install_block_reason(4242, tribe_id=tribe.pk + 1)
        )
        self.assertIsNone(install_block_reason(4242, tribe_id=tribe.pk))

    def test_fishermen_is_an_alliance_server_for_installs(self):
        group = TribeGroup.objects.create(
            tribe=Tribe.objects.create(name="Pulse", slug="pulse-b"),
            name="Fishermen",
            code="pulse.fishermen-b",
        )
        TribeExternalGuild.objects.create(
            tribe_group=group, guild=self.guild, member_role_id=1
        )
        self.assertEqual("alliance_server", install_block_reason(4242))


class MappingSaveTestCase(GuildRoleFixture):
    def setUp(self):
        super().setUp()
        self.guild.roles = [
            {"id": str(ROLE_MEMBER), "name": "Members", "assignable": True},
            {
                "id": str(ROLE_DIRECTOR),
                "name": "Directors",
                "assignable": True,
            },
        ]
        self.guild.roles_checked_at = timezone.now()
        self.guild.save()

    def test_a_role_cannot_be_saved_twice(self):
        with self.assertRaises(MappingError) as raised:
            replace_role_mappings(
                self.guild,
                [
                    {"state": "member", "role_id": str(ROLE_MEMBER)},
                    {"state": "director", "role_id": str(ROLE_MEMBER)},
                ],
                set(CORPORATION_STATES),
            )
        self.assertEqual("duplicate_role", raised.exception.code)

    def test_a_tribe_cannot_map_a_corporation_office(self):
        with self.assertRaises(MappingError) as raised:
            replace_role_mappings(
                self.guild,
                [{"state": "director", "role_id": str(ROLE_DIRECTOR)}],
                set(TRIBE_STATES),
            )
        self.assertEqual("state_not_allowed", raised.exception.code)

    def test_clearing_a_state_drops_its_row(self):
        self.map("member", ROLE_MEMBER)
        with self.captureOnCommitCallbacks(execute=False):
            replace_role_mappings(
                self.guild,
                [{"state": "member", "role_id": None}],
                set(CORPORATION_STATES),
            )
        self.assertFalse(self.guild.role_mappings.exists())


class SnapshotAndPickerTestCase(GuildRoleFixture):
    def _snapshot(self, client, member_roles, roles):
        """Store a snapshot. The member payload has no permissions field,
        matching GET /guilds/{id}/members/{id}."""
        self.guild.can_manage_roles = False
        self.guild.save(update_fields=["can_manage_roles"])
        client.get_current_user.return_value = {"id": "5"}
        client.get_user.return_value = {
            "roles": [str(role_id) for role_id in member_roles],
        }
        client.get_roles.return_value = roles
        self.assertTrue(snapshot_guild_roles(self.guild))
        self.guild.refresh_from_db()

    @patch(CLIENT)
    def test_snapshot_marks_roles_the_bot_can_assign(self, client_cls):
        client = client_cls.for_guild.return_value
        self.map("director", ROLE_DIRECTOR)
        self._snapshot(
            client,
            ["2"],
            [
                role("4242", "@everyone", 0),
                role("2", "Bot", 5, MANAGE_ROLES, managed=True),
                role(ROLE_MEMBER, "Members", 1),
                role(ROLE_DIRECTOR, "High", 6),
            ],
        )
        by_id = {row["id"]: row for row in self.guild.roles}
        self.assertTrue(self.guild.can_manage_roles)
        self.assertTrue(by_id[str(ROLE_MEMBER)]["assignable"])
        self.assertFalse(by_id[str(ROLE_DIRECTOR)]["assignable"])
        self.assertFalse(by_id["4242"]["assignable"])
        self.assertFalse(by_id["2"]["assignable"])
        self.assertEqual(
            "above_bot",
            self.guild.role_mappings.get(state="director").problem,
        )

    @patch(CLIENT)
    def test_snapshot_ignores_manage_roles_the_bot_does_not_hold(
        self, client_cls
    ):
        client = client_cls.for_guild.return_value
        self._snapshot(
            client,
            ["2"],
            [
                role("4242", "@everyone", 0),
                role("2", "Bot", 5, 1 | (1 << 10), managed=True),
                role("9", "Mods", 4, MANAGE_ROLES),
                role(ROLE_MEMBER, "Members", 1),
            ],
        )
        self.assertFalse(self.guild.can_manage_roles)
        self.assertTrue(self.guild.roles)
        self.assertFalse(any(row["assignable"] for row in self.guild.roles))

    @patch(CLIENT)
    def test_snapshot_counts_administrator_on_the_bot_role(self, client_cls):
        client = client_cls.for_guild.return_value
        self._snapshot(
            client,
            ["2"],
            [
                role("4242", "@everyone", 0),
                role("2", "Bot", 5, ADMINISTRATOR, managed=True),
            ],
        )
        self.assertTrue(self.guild.can_manage_roles)

    @patch(CLIENT)
    def test_snapshot_counts_manage_roles_on_everyone(self, client_cls):
        client = client_cls.for_guild.return_value
        self._snapshot(
            client,
            ["2"],
            [
                role("4242", "@everyone", 0, MANAGE_ROLES),
                role("2", "Bot", 5, managed=True),
                role(ROLE_MEMBER, "Members", 1),
            ],
        )
        self.assertTrue(self.guild.can_manage_roles)
        by_id = {row["id"]: row for row in self.guild.roles}
        self.assertTrue(by_id[str(ROLE_MEMBER)]["assignable"])

    def test_a_tribe_server_stays_out_of_admin_channel_pickers(self):
        tribe = Tribe.objects.create(
            name="Caps", slug="caps-picker", discord_guild=self.guild
        )
        self.corporation.discord_guild = None
        self.corporation.save()
        self.assertNotIn(self.guild, admin_picker_guilds())
        self.guild.is_primary = True
        self.guild.save()
        self.assertIn(self.guild, admin_picker_guilds())
        tribe.delete()


class RoleEndpointTestCase(GuildRoleFixture):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.guild.roles = [
            {"id": str(ROLE_MEMBER), "name": "Members", "assignable": True},
            {
                "id": str(ROLE_DIRECTOR),
                "name": "Directors",
                "assignable": True,
            },
        ]
        self.guild.roles_checked_at = timezone.now()
        self.guild.save()
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.user)}"}

    def test_a_director_saves_corporation_roles(self):
        url = (
            "/api/eveonline/corporations/corporations/"
            f"{self.corporation.corporation_id}/discord/roles"
        )
        response = self.client.put(
            url,
            data={
                "mappings": [
                    {"state": "member", "role_id": str(ROLE_MEMBER)},
                    {"state": "director", "role_id": str(ROLE_DIRECTOR)},
                ]
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(200, response.status_code)
        states = {
            row["state"]: row["role_id"]
            for row in response.json()["role_sync"]["mappings"]
        }
        self.assertEqual(str(ROLE_MEMBER), states["member"])
        self.assertEqual(str(ROLE_DIRECTOR), states["director"])

        other = User.objects.create(username="member")
        denied = self.client.put(
            url,
            data={"mappings": []},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(other)}",
        )
        self.assertEqual(403, denied.status_code)

    def test_a_chief_maps_tribe_roles_and_not_offices(self):
        tribe = Tribe.objects.create(
            name="Caps",
            slug="caps-api",
            chief=self.user,
            discord_guild=self.guild,
        )
        self.corporation.discord_guild = None
        self.corporation.discord_bot_status = ""
        self.corporation.save()
        detail = self.client.get(f"/api/tribes/{tribe.pk}", **self.auth)
        self.assertTrue(detail.json()["can_manage_discord"])
        stranger = User.objects.create(username="pilot")
        hidden = self.client.get(
            f"/api/tribes/{tribe.pk}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(stranger)}",
        )
        self.assertFalse(hidden.json()["can_manage_discord"])

        url = f"/api/tribes/{tribe.pk}/discord"
        denied = self.client.get(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(stranger)}"
        )
        self.assertEqual(403, denied.status_code)
        office = self.client.put(
            url,
            data={
                "mappings": [
                    {"state": "director", "role_id": str(ROLE_DIRECTOR)}
                ]
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(400, office.status_code)
        self.assertEqual("state_not_allowed", office.json()["detail"])
        saved = self.client.put(
            url,
            data={
                "mappings": [{"state": "member", "role_id": str(ROLE_MEMBER)}]
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(200, saved.status_code)
        self.assertEqual("Members", saved.json()["roles"][0]["name"])

    @patch(
        "eveonline.endpoints.corporations.post_corporation_discord_roles_refresh.queue_snapshot"
    )
    def test_a_director_refetches_roles(self, queue_snapshot):
        url = (
            "/api/eveonline/corporations/corporations/"
            f"{self.corporation.corporation_id}/discord/roles/refresh"
        )
        response = self.client.post(url, **self.auth)
        self.assertEqual(200, response.status_code)
        self.assertIsNotNone(response.json()["role_sync"]["checked_at"])
        queue_snapshot.assert_called_once_with(self.guild.pk)

        stranger = User.objects.create(username="refresh-stranger")
        denied = self.client.post(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(stranger)}"
        )
        self.assertEqual(403, denied.status_code)

        self.corporation.discord_guild = None
        self.corporation.discord_bot_status = ""
        self.corporation.save()
        missing = self.client.post(url, **self.auth)
        self.assertEqual(400, missing.status_code)
        self.assertEqual("not_connected", missing.json()["detail"])

    @patch(
        "tribes.endpoints.tribe_discord.post_tribe_discord_refresh.queue_snapshot"
    )
    def test_a_chief_refetches_roles(self, queue_snapshot):
        tribe = Tribe.objects.create(
            name="Caps",
            slug="caps-refresh",
            chief=self.user,
            discord_guild=self.guild,
        )
        url = f"/api/tribes/{tribe.pk}/discord/refresh"
        response = self.client.post(url, **self.auth)
        self.assertEqual(200, response.status_code)
        self.assertIsNotNone(response.json()["checked_at"])
        queue_snapshot.assert_called_once_with(self.guild.pk)

        stranger = User.objects.create(username="refresh-pilot")
        denied = self.client.post(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(stranger)}"
        )
        self.assertEqual(403, denied.status_code)

        tribe.discord_guild = None
        tribe.save()
        missing = self.client.post(url, **self.auth)
        self.assertEqual(400, missing.status_code)
        self.assertEqual("not_connected", missing.json()["detail"])

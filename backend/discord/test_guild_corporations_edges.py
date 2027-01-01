"""Edge cases for other corporations in a Discord setup (#4236)."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.utils import timezone

from discord.guild_roles import reconcile_guild_role_mappings
from discord.models import DiscordGuild, DiscordGuildCorporation
from discord.test_guild_corporations import (
    BASE,
    FOUNDRY,
    HAULAGE,
    NOTIFY,
    ROLE_FOUNDRY,
    ROLE_HAULER,
    AddedCorporationFixture,
)
from discord.test_guild_roles import CLIENT, ROLE_MEMBER, member
from eveonline.models import EveAlliance, EveCharacter

RELEASE = (
    "eveonline.tasks.corporations.release_corporation_discord_guild.delay"
)


class EdgeFixture(AddedCorporationFixture):
    def alt(self, user, character_id, corporation_id):
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=f"alt{character_id}",
            user=user,
            corporation_id=corporation_id,
        )

    def haulage(self):
        self.hauler_ceo = self.pilot(610, "haulerceo", HAULAGE)
        return self.corp(HAULAGE, "Haulage", self.hauler_ceo)

    def second_server(self):
        guild = DiscordGuild.objects.create(
            guild_id=4343,
            name="Second",
            is_active=True,
            can_manage_roles=True,
            roles=self.guild.roles,
            roles_checked_at=timezone.now(),
        )
        corporation = self.corp(98000009, "Second", self.user)
        corporation.discord_guild = guild
        corporation.discord_bot_status = "ok"
        corporation.save()
        return guild

    def answer(self, offer_id, accept=True, user=None, corporation=None):
        return self.call(
            "post",
            f"offers/{offer_id}",
            user or self.foundry_ceo,
            {"accept": accept},
            corporation or self.foundry,
        )

    def save(self, corporations, mappings=()):
        data = {"mappings": list(mappings), "corporations": corporations}
        return self.call("put", "roles", self.user, data)

    def rows(self):
        return sorted(
            self.guild.added_corporations.values_list(
                "corporation__corporation_id", "role_id"
            )
        )


class AccessTestCase(EdgeFixture):
    def test_signed_out_can_do_nothing(self):
        row = self.add(accepted=False)
        host = f"{BASE}{self.corporation.corporation_id}/discord/"
        for method, url in (
            ("get", host + "corporations"),
            ("post", host + "corporations"),
            ("put", host + "roles"),
            ("post", f"{BASE}{FOUNDRY}/discord/offers/{row.pk}"),
        ):
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(
                    url, data={}, content_type="application/json"
                )
                self.assertEqual(401, response.status_code)

    def test_an_offer_id_only_works_for_its_corporation(self):
        row = self.add(accepted=False)
        haulage = self.haulage()
        other = self.answer(row.pk, True, self.hauler_ceo, haulage)
        self.assertEqual("offer_gone", other.json()["detail"])
        direct = self.answer(row.pk, True, self.hauler_ceo)
        self.assertEqual(403, direct.status_code)
        self.assertEqual("offer_gone", self.answer(999999).json()["detail"])
        row.refresh_from_db()
        self.assertIsNone(row.accepted_at)

    def test_accepting_twice(self):
        row = self.add(accepted=False)
        self.assertEqual(200, self.answer(row.pk).status_code)
        row.refresh_from_db()
        first = row.accepted_at
        self.assertEqual("offer_gone", self.answer(row.pk).json()["detail"])
        row.refresh_from_db()
        self.assertEqual(first, row.accepted_at)

    @patch(NOTIFY)
    def test_a_removed_pending_offer_cannot_be_accepted(self, _):
        row = self.add(accepted=False)
        self.save([{"corporation_id": FOUNDRY, "remove": True}])
        self.assertEqual("offer_gone", self.answer(row.pk).json()["detail"])
        self.assertEqual([], self.rows())

    def test_saving_a_pending_row_does_not_accept_it(self):
        row = self.add(accepted=False)
        response = self.save(
            [{"corporation_id": FOUNDRY, "role_id": str(ROLE_HAULER)}]
        )
        self.assertEqual(200, response.status_code)
        row.refresh_from_db()
        self.assertEqual(ROLE_HAULER, row.role_id)
        self.assertIsNone(row.accepted_at)


class RoleIdTestCase(EdgeFixture):
    @patch(NOTIFY)
    def test_adding_with_a_bad_role_id(self, _):
        for role_id in ("abc", "-5", "1.5", "9" * 30):
            with self.subTest(role_id=role_id):
                response = self.post_add(role_id=role_id)
                self.assertEqual(400, response.status_code)
                self.assertEqual([], self.rows())

    def test_saving_a_bad_role_id(self):
        self.add()
        for role_id in ("abc", "-5", "1.5", "9" * 30, "1"):
            with self.subTest(role_id=role_id):
                response = self.save(
                    [{"corporation_id": FOUNDRY, "role_id": role_id}]
                )
                self.assertEqual(400, response.status_code)
                self.assertEqual([(FOUNDRY, ROLE_FOUNDRY)], self.rows())

    def test_saving_one_role_on_two_rows(self):
        self.add()
        self.add(role_id=ROLE_HAULER, corporation=self.haulage())
        taken = {"corporation_id": HAULAGE, "role_id": str(ROLE_FOUNDRY)}
        both = [
            {"corporation_id": FOUNDRY, "role_id": str(ROLE_MEMBER)},
            {"corporation_id": HAULAGE, "role_id": str(ROLE_MEMBER)},
        ]
        for corporations in ([taken], both):
            with self.subTest(corporations=corporations):
                response = self.save(corporations)
                self.assertEqual("duplicate_role", response.json()["detail"])
                self.assertEqual(
                    [(FOUNDRY, ROLE_FOUNDRY), (HAULAGE, ROLE_HAULER)],
                    self.rows(),
                )


class AltTestCase(EdgeFixture):
    @patch(CLIENT)
    def test_alts_in_two_added_corporations_get_both_roles(self, client_cls):
        self.add()
        self.add(role_id=ROLE_HAULER, corporation=self.haulage())
        self.alt(self.worker, 30001, HAULAGE)
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [member(601, [])]
        reconcile_guild_role_mappings(self.guild.pk)
        self.assertEqual(
            {(601, ROLE_FOUNDRY), (601, ROLE_HAULER)},
            {call.args for call in client.add_user_role.call_args_list},
        )

    @patch(CLIENT)
    def test_a_role_stays_while_one_alt_qualifies(self, client_cls):
        self.map("member", ROLE_MEMBER)
        self.add()
        self.alt(self.worker, 30001, 1)
        self.alt(self.worker, 30002, self.corporation.corporation_id)
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [
            member(601, [ROLE_MEMBER, ROLE_FOUNDRY])
        ]
        reconcile_guild_role_mappings(self.guild.pk)
        client.remove_user_role.assert_not_called()
        client.add_user_role.assert_not_called()


class CorporationChangeTestCase(EdgeFixture):
    def leave_alliance(self):
        self.foundry.alliance = EveAlliance.objects.create(
            alliance_id=5, name="Elsewhere"
        )
        self.foundry.save()

    @patch(CLIENT)
    def test_a_corporation_that_left_the_alliance_gets_no_role(
        self, client_cls
    ):
        self.add()
        self.leave_alliance()
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [member(601, [])]
        reconcile_guild_role_mappings(self.guild.pk)
        client.add_user_role.assert_not_called()

    def test_an_offer_cannot_be_accepted_after_leaving(self):
        row = self.add(accepted=False)
        self.leave_alliance()
        self.assertNotEqual(200, self.answer(row.pk).status_code)
        row.refresh_from_db()
        self.assertIsNone(row.accepted_at)


class ServerTestCase(EdgeFixture):
    def test_the_same_corporation_on_two_servers(self):
        first = self.add(accepted=False)
        second = DiscordGuildCorporation.objects.create(
            guild=self.second_server(),
            corporation=self.foundry,
            role_id=ROLE_FOUNDRY,
        )
        response = self.answer(first.pk)
        self.assertEqual(
            [second.pk], [o["id"] for o in response.json()["offers"]]
        )
        self.assertEqual(200, self.answer(second.pk, False).status_code)
        first.refresh_from_db()
        self.assertIsNotNone(first.accepted_at)

    def test_its_own_server_is_untouched_and_separate(self):
        own = DiscordGuild.objects.create(
            guild_id=5555, name="Own", is_active=True
        )
        self.foundry.discord_guild = own
        self.foundry.discord_bot_status = "ok"
        self.foundry.save()
        row = self.add(accepted=False)
        self.assertEqual(200, self.answer(row.pk).status_code)
        self.foundry.refresh_from_db()
        self.assertEqual(own, self.foundry.discord_guild)
        self.assertEqual("ok", self.foundry.discord_bot_status)
        self.assertFalse(own.added_corporations.exists())
        with patch(RELEASE):
            self.call(
                "delete", "bot", self.foundry_ceo, corporation=self.foundry
            )
        self.assertEqual([(FOUNDRY, ROLE_FOUNDRY)], self.rows())

    @patch(RELEASE)
    def test_disconnecting_kills_the_pending_offer(self, _):
        row = self.add(accepted=False)
        admin = User.objects.create(username="admin", is_superuser=True)
        self.assertEqual(200, self.call("delete", "bot", admin).status_code)
        self.assertEqual([], self.rows())
        self.assertEqual("offer_gone", self.answer(row.pk).json()["detail"])

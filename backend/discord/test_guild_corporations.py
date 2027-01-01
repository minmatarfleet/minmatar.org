"""Other corporations in a corporation's Discord setup (#4236)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.testing import make_token
from discord import bot_permissions
from discord.guild_access import _allowed_user_ids
from discord.guild_corporations import add_corporation, added_payload
from discord.guild_departures import find_departed
from discord.guild_roles import (
    MANAGE_ROLES,
    clear_role_mappings,
    reconcile_guild_role_mappings,
    snapshot_guild_roles,
)
from discord.models import DiscordGuild, DiscordGuildCorporation, DiscordUser
from discord.test_guild_roles import (
    CLIENT,
    ROLE_MEMBER,
    ROLE_OTHER,
    GuildRoleFixture,
    member,
    role,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
)
from eveonline.tests.member_alliance import member_alliance

ROLE_FOUNDRY = 9010
ROLE_HAULER = 9011
FOUNDRY = 98000001
HAULAGE = 98000002
BASE = "/api/eveonline/corporations/corporations/"
NOTIFY = "notifications.service.notify_user"


class AddedCorporationFixture(GuildRoleFixture):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.guild.roles = [
            {"id": str(role_id), "name": name, "assignable": True}
            for role_id, name in (
                (ROLE_MEMBER, "Members"),
                (ROLE_FOUNDRY, "Foundry"),
                (ROLE_HAULER, "Hauler"),
            )
        ]
        self.guild.roles_checked_at = timezone.now()
        self.guild.save()
        self.foundry_ceo = self.pilot(600, "foundryceo", FOUNDRY)
        self.foundry = self.corp(FOUNDRY, "Foundry", self.foundry_ceo)
        self.worker = self.pilot(601, "worker", FOUNDRY)

    def corp(self, corporation_id, name, ceo=None, alliance=True):
        return EveCorporation.objects.create(
            corporation_id=corporation_id,
            name=name,
            ticker=name[:5].upper(),
            alliance=member_alliance() if alliance else None,
            ceo=ceo.evecharacter_set.first() if ceo else None,
        )

    def pilot(self, discord_id, name, corporation_id):
        user = User.objects.create(username=name)
        EveCharacter.objects.create(
            character_id=20000 + discord_id,
            character_name=name,
            user=user,
            corporation_id=corporation_id,
        )
        DiscordUser.objects.create(id=discord_id, discord_tag=name, user=user)
        return user

    def add(self, accepted=True, role_id=ROLE_FOUNDRY, corporation=None):
        return DiscordGuildCorporation.objects.create(
            guild=self.guild,
            corporation=corporation or self.foundry,
            role_id=role_id,
            accepted_at=timezone.now() if accepted else None,
        )

    def call(self, method, path, user, data=None, corporation=None):
        corporation = corporation or self.corporation
        return getattr(self.client, method)(
            f"{BASE}{corporation.corporation_id}/discord/{path}",
            data=data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def post_add(self, user=None, corporation_id=FOUNDRY, role_id=None):
        return self.call(
            "post",
            "corporations",
            user or self.user,
            {
                "corporation_id": corporation_id,
                "role_id": str(role_id or ROLE_FOUNDRY),
            },
        )


class RoleSyncTestCase(AddedCorporationFixture):
    @patch(CLIENT)
    def test_members_of_an_added_corporation_get_and_lose_its_role(
        self, client_cls
    ):
        self.map("member", ROLE_MEMBER)
        self.add()
        self.pilot(602, "left", 1)
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [
            member(601, [ROLE_OTHER]),
            member(602, [ROLE_FOUNDRY, ROLE_OTHER]),
        ]
        reconcile_guild_role_mappings(self.guild.pk)
        client.add_user_role.assert_called_once_with(601, ROLE_FOUNDRY)
        client.remove_user_role.assert_called_once_with(602, ROLE_FOUNDRY)

    @patch(CLIENT)
    def test_roles_sync_with_only_an_added_corporation(self, client_cls):
        self.add()
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [member(601, [])]
        # The pass over every server finds this one too.
        reconcile_guild_role_mappings()
        client.add_user_role.assert_called_once_with(601, ROLE_FOUNDRY)

    @patch(CLIENT)
    def test_nothing_changes_until_it_accepts(self, client_cls):
        self.map("member", ROLE_MEMBER)
        self.add(accepted=False)
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [
            member(601, []),
            # Given by hand before the corporation answered.
            member(600, [ROLE_FOUNDRY]),
        ]
        reconcile_guild_role_mappings(self.guild.pk)
        client.add_user_role.assert_not_called()
        client.remove_user_role.assert_not_called()

    @patch(CLIENT)
    def test_its_members_lose_the_role_when_it_leaves_the_alliance(
        self, client_cls
    ):
        self.add()
        self.foundry.alliance = None
        self.foundry.save()
        client = client_cls.for_guild.return_value
        client.get_members.return_value = [member(601, [ROLE_FOUNDRY])]
        reconcile_guild_role_mappings(self.guild.pk)
        client.remove_user_role.assert_called_once_with(601, ROLE_FOUNDRY)
        client.add_user_role.assert_not_called()

    @patch(CLIENT)
    def test_a_deleted_role_is_reported_on_its_row(self, client_cls):
        row = self.add()
        client = client_cls.for_guild.return_value
        client.get_current_user.return_value = {"id": "1"}
        client.get_user.return_value = {"roles": ["50"]}
        client.get_roles.return_value = [role(50, "Bot", 9, MANAGE_ROLES)]
        snapshot_guild_roles(self.guild)
        row.refresh_from_db()
        self.assertEqual("missing", row.problem)


class MemberRulesTestCase(AddedCorporationFixture):
    def test_corporation_members_counts_the_added_ones(self):
        self.guild.member_policy = DiscordGuild.MEMBER_POLICY_CORPORATION
        row = self.add(accepted=False)
        self.assertNotIn(
            self.worker.pk, _allowed_user_ids(self.guild, self.corporation)
        )
        row.accepted_at = timezone.now()
        row.save()
        allowed = _allowed_user_ids(self.guild, self.corporation)
        self.assertIn(self.worker.pk, allowed)
        self.assertIn(self.user.pk, allowed)

    def departed(self):
        members = [
            {
                "user": {"id": "700", "username": "mover"},
                "roles": [str(ROLE_OTHER)],
            }
        ]
        roles = [role(50, "Bot", 9, MANAGE_ROLES), role(ROLE_OTHER, "X", 2)]
        rows, _ = find_departed(
            self.guild,
            self.corporation,
            members,
            roles,
            {"roles": ["50"]},
            None,
        )
        return [row["discord_id"] for row in rows]

    def test_a_pilot_has_left_only_after_leaving_all_of_them(self):
        mover = self.pilot(700, "mover", FOUNDRY)
        character = mover.evecharacter_set.first()
        EveCharacterCorporationHistory.objects.create(
            character=character,
            record_id=1,
            corporation_id=self.corporation.corporation_id,
            start_date=timezone.now() - timedelta(days=9),
        )
        # Moved to a corporation that isn't in the setup.
        self.assertEqual([700], self.departed())
        self.add()
        self.assertEqual([], self.departed())

    def test_leaving_an_added_corporation_counts_as_leaving(self):
        mover = self.pilot(700, "mover", 1)
        EveCharacterCorporationHistory.objects.create(
            character=mover.evecharacter_set.first(),
            record_id=1,
            corporation_id=FOUNDRY,
            start_date=timezone.now() - timedelta(days=9),
        )
        self.assertEqual([], self.departed())
        self.add()
        self.assertEqual([700], self.departed())

    def test_one_that_left_the_alliance_stops_counting(self):
        self.guild.member_policy = DiscordGuild.MEMBER_POLICY_CORPORATION
        self.add()
        self.foundry.alliance = None
        self.foundry.save()
        mover = self.pilot(700, "mover", FOUNDRY)
        EveCharacterCorporationHistory.objects.create(
            character=mover.evecharacter_set.first(),
            record_id=1,
            corporation_id=FOUNDRY,
            start_date=timezone.now() - timedelta(days=9),
        )
        self.assertNotIn(
            mover.pk, _allowed_user_ids(self.guild, self.corporation)
        )
        self.assertEqual([700], self.departed())
        row = added_payload(self.guild)[0]
        self.assertEqual((True, False), (row["accepted"], row["counts"]))

    def test_disconnecting_forgets_the_added_corporations(self):
        self.add()
        self.corporation.discord_guild = None
        self.corporation.save()
        clear_role_mappings(self.guild)
        self.assertFalse(self.guild.added_corporations.exists())

    def test_the_bot_still_needs_to_give_roles_for_an_added_one(self):
        self.add()
        uses = bot_permissions.used_by_others(
            self.guild, bot_permissions.TRIBE, 0
        )
        self.assertIn(bot_permissions.ROLES, uses)


class AddTestCase(AddedCorporationFixture):
    @patch(NOTIFY)
    def test_added_corporations_have_a_limit(self, _):
        self.add()
        self.corp(HAULAGE, "Haulage")
        with patch("discord.guild_corporations.MAX_ADDED", 1):
            response = self.post_add(None, HAULAGE, ROLE_HAULER)
        self.assertEqual("too_many_corporations", response.json()["detail"])

    @patch(NOTIFY)
    def test_adding_asks_the_other_ceo_first(self, notify):
        response = self.post_add()
        self.assertEqual(200, response.status_code)
        row = response.json()["added_corporations"][0]
        self.assertEqual(FOUNDRY, row["corporation_id"])
        self.assertEqual(str(ROLE_FOUNDRY), row["role_id"])
        self.assertFalse(row["accepted"])
        self.assertEqual(self.foundry_ceo, notify.call_args.args[0])
        # The message opens the section with the Accept card.
        self.assertTrue(
            notify.call_args.args[2]["url"].endswith(
                "/?section=discord#settings"
            )
        )

    @patch(NOTIFY)
    def test_the_directors_are_asked_when_the_ceo_is_not_here(self, notify):
        haulage = self.corp(HAULAGE, "Haulage")
        director = self.pilot(610, "director", HAULAGE)
        haulage.directors.add(director.evecharacter_set.first())
        self.assertEqual(
            200, self.post_add(None, HAULAGE, ROLE_HAULER).status_code
        )
        notify.assert_called_once()
        self.assertEqual(director, notify.call_args.args[0])

    @patch(NOTIFY)
    def test_someone_who_leads_both_adds_it_in_one_step(self, notify):
        self.foundry.directors.add(self.ceo)
        with patch("discord.guild_corporations.queue_reconcile") as queue:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.post_add()
        self.assertTrue(response.json()["added_corporations"][0]["accepted"])
        queue.assert_called_once_with(self.guild.pk)
        notify.assert_not_called()

    @patch(NOTIFY)
    def test_a_superuser_does_not_answer_for_the_other_corporation(self, _):
        admin = User.objects.create(username="admin", is_superuser=True)
        response = self.post_add(admin)
        self.assertFalse(response.json()["added_corporations"][0]["accepted"])

    def test_who_may_add_and_see_the_list(self):
        for method in ("get", "post"):
            response = self.call(
                method,
                "corporations",
                self.foundry_ceo,
                {"corporation_id": FOUNDRY} if method == "post" else None,
            )
            self.assertEqual(403, response.status_code)

    @patch(NOTIFY)
    def test_what_cannot_be_added(self, _):
        self.corp(HAULAGE, "Outsiders", alliance=False)
        self.map("member", ROLE_MEMBER)
        for corporation_id, role_id, code in (
            (HAULAGE, ROLE_HAULER, "corporation_not_available"),
            (
                self.corporation.corporation_id,
                ROLE_HAULER,
                "corporation_not_available",
            ),
            (FOUNDRY, ROLE_MEMBER, "duplicate_role"),
            (FOUNDRY, 1, "unknown_role"),
        ):
            with self.subTest(code=code, corporation_id=corporation_id):
                response = self.post_add(None, corporation_id, role_id)
                self.assertEqual(400, response.status_code)
                self.assertEqual(code, response.json()["detail"])
        self.assertEqual(200, self.post_add().status_code)
        self.assertEqual(
            "corporation_not_available",
            self.post_add(role_id=ROLE_HAULER).json()["detail"],
        )

    def test_the_list_puts_corporations_you_lead_first(self):
        self.corp(HAULAGE, "Zulu Haulage", self.user)
        self.corp(98000003, "Outsiders", alliance=False)
        rows = self.call("get", "corporations", self.user).json()
        self.assertEqual(
            [("Zulu Haulage", True), ("Foundry", False)],
            [(row["name"], row["leads"]) for row in rows],
        )

    def test_a_corporation_without_a_ceo_account_can_be_added(self):
        haulage = self.corp(HAULAGE, "Haulage")
        row = add_corporation(
            self.guild, self.corporation, HAULAGE, None, self.user
        )
        self.assertEqual(haulage, row.corporation)
        self.assertIsNone(row.role_id)
        self.assertIsNone(row.accepted_at)


class AnswerTestCase(AddedCorporationFixture):
    def answer(self, row, accept, user=None, corporation=None):
        return self.call(
            "post",
            f"offers/{row.pk}",
            user or self.foundry_ceo,
            {"accept": accept},
            corporation or self.foundry,
        )

    def test_the_offer_shows_and_can_be_accepted(self):
        row = self.add(accepted=False)
        shown = self.call("get", "", self.foundry_ceo, None, self.foundry)
        if shown.status_code == 404:
            shown = self.client.get(
                f"{BASE}{FOUNDRY}/discord",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.foundry_ceo)}",
            )
        offer = shown.json()["offers"][0]
        self.assertEqual("Foundry", offer["role_name"])
        self.assertEqual("Rattini", offer["guild_name"])
        self.assertEqual("Rattini Tribe", offer["from_corporation"]["name"])
        with patch("discord.guild_corporations.queue_reconcile") as queue:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.answer(row, True)
        self.assertEqual(200, response.status_code)
        self.assertEqual([], response.json()["offers"])
        # Its own Discord is still unset.
        self.assertFalse(response.json()["bot"]["connected"])
        row.refresh_from_db()
        self.assertEqual(self.foundry_ceo, row.accepted_by)
        queue.assert_called_once_with(self.guild.pk)
        # Answered: a second press changes nothing.
        again = self.answer(row, False)
        self.assertEqual("offer_gone", again.json()["detail"])

    def test_declining_takes_it_off(self):
        row = self.add(accepted=False)
        self.assertEqual(200, self.answer(row, False).status_code)
        self.assertFalse(self.guild.added_corporations.exists())

    def test_only_the_added_corporations_leaders_answer(self):
        row = self.add(accepted=False)
        self.assertEqual(403, self.answer(row, True, self.user).status_code)
        # Through their own corporation, the offer isn't theirs.
        response = self.answer(row, True, self.user, self.corporation)
        self.assertEqual("offer_gone", response.json()["detail"])
        row.refresh_from_db()
        self.assertIsNone(row.accepted_at)


class SaveTestCase(AddedCorporationFixture):
    def save(self, corporations=None, mappings=()):
        data = {"mappings": list(mappings)}
        if corporations is not None:
            data["corporations"] = corporations
        return self.call("put", "roles", self.user, data)

    def roles(self):
        return dict(
            self.guild.added_corporations.values_list(
                "corporation__corporation_id", "role_id"
            )
        )

    def test_roles_change_swap_and_clear(self):
        haulage = self.corp(HAULAGE, "Haulage")
        self.add()
        self.add(role_id=ROLE_HAULER, corporation=haulage)
        response = self.save(
            [
                {"corporation_id": FOUNDRY, "role_id": str(ROLE_HAULER)},
                {"corporation_id": HAULAGE, "role_id": str(ROLE_FOUNDRY)},
            ]
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(
            {FOUNDRY: ROLE_HAULER, HAULAGE: ROLE_FOUNDRY}, self.roles()
        )
        self.save([{"corporation_id": FOUNDRY, "role_id": None}])
        self.assertEqual({FOUNDRY: None, HAULAGE: ROLE_FOUNDRY}, self.roles())

    def test_an_older_page_keeps_them_and_a_removed_row_goes(self):
        self.add()
        self.save()
        self.assertEqual({FOUNDRY: ROLE_FOUNDRY}, self.roles())
        # Its role is free for another row in the same save.
        response = self.save(
            [{"corporation_id": FOUNDRY, "remove": True}],
            [{"state": "member", "role_id": str(ROLE_FOUNDRY)}],
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual({}, self.roles())

    def test_one_role_for_one_row(self):
        self.add()
        response = self.save(
            None, [{"state": "member", "role_id": str(ROLE_FOUNDRY)}]
        )
        self.assertEqual("duplicate_role", response.json()["detail"])
        # Nothing was half saved.
        self.assertFalse(self.guild.role_mappings.exists())
        self.assertEqual({FOUNDRY: ROLE_FOUNDRY}, self.roles())

    def test_saving_cannot_add_one_without_asking(self):
        self.save([{"corporation_id": FOUNDRY, "role_id": str(ROLE_HAULER)}])
        self.assertEqual({}, self.roles())

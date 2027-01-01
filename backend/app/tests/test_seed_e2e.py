"""manage.py seed_e2e: the end-to-end stack's personas and data."""

import importlib
import json
import sys
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import signals
from django.test import TestCase

from campaigns.models import Campaign
from campaigns.services import disclosure
from discord.models import DiscordUser
from eveonline.helpers.characters import user_primary_character
from fleets.models import EveFleet
from groups.helpers.feature_access import can_use_feature
from groups.models import UserAffiliation
from users.jwt_auth import decode_user_jwt


def _seed() -> dict:
    out = StringIO()
    call_command("seed_e2e", stdout=out)
    return json.loads(out.getvalue().strip().splitlines()[-1])["personas"]


class SeedE2eTest(TestCase):
    def test_personas_sign_in_as_their_users(self):
        personas = _seed()
        self.assertEqual(
            set(personas),
            {
                "admin",
                "member",
                "outsider",
                "coordinator",
                "fc",
                "applicant",
                "joiner",
                "fitter",
                "scout",
                "leader",
                "hoarder",
                "recruiter",
                "two_corps",
                "alt_ceo",
                "dual_citizen",
            },
        )
        for persona in personas.values():
            claims = decode_user_jwt(persona["token"])
            self.assertEqual(claims["user_id"], persona["user_id"])
            # The website reads the Discord account on every signed-in page.
            self.assertTrue(
                DiscordUser.objects.filter(user_id=persona["user_id"]).exists()
            )

    def test_admin_and_member_are_alliance_pilots_and_the_outsider_is_not(
        self,
    ):
        personas = _seed()
        admin = User.objects.get(id=personas["admin"]["user_id"])
        member = User.objects.get(id=personas["member"]["user_id"])
        outsider = User.objects.get(id=personas["outsider"]["user_id"])
        self.assertTrue(admin.is_superuser)
        self.assertFalse(member.is_superuser)
        for user in (admin, member):
            self.assertEqual(
                UserAffiliation.objects.get(user=user).affiliation.name,
                "Alliance",
            )
            self.assertIsNotNone(user_primary_character(user))
        self.assertFalse(
            UserAffiliation.objects.filter(user=outsider).exists()
        )
        self.assertIsNone(user_primary_character(outsider))

    def test_the_fc_sees_capital_intel_without_being_a_superuser(self):
        personas = _seed()
        fc = User.objects.get(id=personas["fc"]["user_id"])
        member = User.objects.get(id=personas["member"]["user_id"])
        self.assertFalse(fc.is_superuser)
        self.assertTrue(can_use_feature(fc, "intel.capitals"))
        self.assertFalse(can_use_feature(member, "intel.capitals"))

    def test_coordinator_is_invited_to_the_campaign_from_outside(self):
        personas = _seed()
        coordinator = User.objects.get(id=personas["coordinator"]["user_id"])
        campaign = Campaign.objects.get(slug="e2e-push")
        self.assertEqual(
            disclosure.role(coordinator, campaign), disclosure.COORDINATOR
        )
        # Not an alliance pilot: only the invite opens the campaign to them.
        self.assertFalse(can_use_feature(coordinator, "campaigns.view"))

    def test_seeds_the_live_and_finished_fleets_the_specs_open(self):
        _seed()
        self.assertEqual(EveFleet.objects.get(id=123).status, "active")
        self.assertEqual(EveFleet.objects.get(id=124).status, "complete")
        # The live fleet has a ship to pick (the fleet_signed_up spec).
        self.assertEqual(
            list(
                EveFleet.objects.get(id=123).fleet_fittings.values_list(
                    "name", flat=True
                )
            ),
            ["AC Rifter"],
        )

    def test_fleet_commanders_group_has_a_ranked_and_an_unranked_fc(self):
        # pylint: disable=import-outside-toplevel
        from tribes.models import TribeGroup

        personas = _seed()
        group = TribeGroup.objects.get(code="pulse.fleet-commanders")
        self.assertEqual((group.tribe_id, group.id), (960, 961))
        ranks = {
            membership.user.username: (
                membership.rank.name if membership.rank else None
            )
            for membership in group.memberships.filter(status="active")
        }
        admin = User.objects.get(id=personas["admin"]["user_id"]).username
        fc = User.objects.get(id=personas["fc"]["user_id"]).username
        self.assertEqual(ranks, {admin: "Strategic FC", fc: None})

    def _recruits(self, persona, **params):
        response = self.client.get(
            "/api/applications/recruits",
            params,
            HTTP_AUTHORIZATION=f"Bearer {persona['token']}",
        )
        self.assertEqual(200, response.status_code)
        return response.json()

    def test_recruits_have_every_status_for_the_recruits_tab(self):
        personas = _seed()
        led = self._recruits(personas["leader"])["recruits"]
        self.assertEqual(
            [
                (
                    row["character_name"],
                    row["recruited_by"],
                    row["status"],
                    row["moved_to"],
                )
                for row in led
            ],
            [
                ("Ilsa Sorn", "Lena Corvus", "not_in_game", None),
                ("Kaelen Vorn", "Halla Brenn", "trial", None),
                ("Orrin Dahl", None, "trial", None),
                ("Mira Aldis", "Lena Corvus", "on_leave", None),
                ("Jorin Dask", "Lena Corvus", "member", None),
                ("Pell Eskar", "Halla Brenn", "moved", "Cinder Vanguard"),
                ("Rusk Ulma", "Halla Brenn", "left", None),
            ],
        )
        accepted = self._recruits(personas["recruiter"])
        self.assertEqual("recruiter", accepted["view"])
        self.assertEqual(
            ["Kaelen Vorn", "Pell Eskar", "Rusk Ulma"],
            [row["character_name"] for row in accepted["recruits"]],
        )

    def test_the_leader_of_two_starts_on_their_mains_corporation(self):
        persona = _seed()["two_corps"]
        shown = self._recruits(persona)
        self.assertEqual(98003815, shown["corporation_id"])
        self.assertEqual(
            ["Nessa Quill", "Toma Rask"],
            [row["character_name"] for row in shown["recruits"]],
        )
        other = self._recruits(persona, corporation_id=23456)
        self.assertEqual(7, len(other["recruits"]))
        user = User.objects.get(id=persona["user_id"])
        self.assertFalse(can_use_feature(user, "applications.manage"))

    def test_a_recruiter_with_an_alt_corporation_starts_on_their_own(self):
        persona = _seed()["alt_ceo"]
        shown = self._recruits(persona)
        self.assertEqual("recruiter", shown["view"])
        self.assertEqual(
            ["Nessa Quill"],
            [row["character_name"] for row in shown["recruits"]],
        )
        alts = self._recruits(persona, corporation_id=98003783)
        self.assertEqual(
            ["Bram Oster"],
            [row["character_name"] for row in alts["recruits"]],
        )

    def test_refuses_a_database_with_users(self):
        User.objects.create(username="someone")
        with self.assertRaisesRegex(CommandError, "needs an empty database"):
            _seed()
        self.assertEqual(User.objects.count(), 1)

    def test_puts_back_the_signal_receivers_it_disconnects(self):
        before = {
            signal: len(signal.receivers)
            for signal in (
                signals.post_save,
                signals.pre_save,
                signals.m2m_changed,
            )
        }
        _seed()
        for signal, count in before.items():
            self.assertEqual(len(signal.receivers), count)


class SettingsE2eTest(TestCase):
    """app.settings_e2e: the test settings on the e2e database, with the
    website's origin allowed to call the API."""

    def _load(self, **env):
        with mock.patch.dict("os.environ", env):
            sys.modules.pop("app.settings_e2e", None)
            return importlib.import_module("app.settings_e2e")

    def test_database_and_origin_come_from_the_stack(self):
        settings = self._load(
            E2E_DB="/tmp/e2e.sqlite3", E2E_FRONTEND_URL="http://127.0.0.1:4390"
        )
        self.assertEqual(
            settings.DATABASES["default"]["NAME"], "/tmp/e2e.sqlite3"
        )
        self.assertIn("http://127.0.0.1:4390", settings.CORS_ALLOWED_ORIGINS)
        self.assertFalse(settings.DEBUG)
        # Still the test settings: no live Discord or ESI.
        self.assertFalse(settings.ALLOW_LIVE_ESI_IN_TESTS)
        self.assertEqual(settings.DISCORD_BOT_TOKEN, "")

    def test_without_an_origin_nothing_is_added(self):
        settings = self._load(E2E_DB="/tmp/e2e.sqlite3", E2E_FRONTEND_URL="")
        self.assertNotIn("", settings.CORS_ALLOWED_ORIGINS)

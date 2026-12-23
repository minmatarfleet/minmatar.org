"""Claiming SRP from the fleet: the 7-day limit, what happened, the fit
check, zKillboard links and the answers a pilot gets (#3788)."""

from collections import Counter
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db.models import signals
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import make_token
from eveonline.client import EsiResponse
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter, EveCharacterKillmail
from feed.models import FeedKillmail
from fittings.models import EveFitting, EveFittingRefit
from fleets.models import (
    EveFleet,
    EveFleetFitting,
    EveFleetInstance,
    EveFleetInstanceMember,
)
from fleets.tests import (
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fleet_reference_data,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import AffiliationType, UserAffiliation
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)
from onboarding.seed import ensure_onboarding_programs
from srp.fit_check import check_fit, killmail_modules
from srp.models import (
    EveFleetShipReimbursement,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from users.helpers import add_user_permission

PILOT = 634915984
GUARDIAN, SLASHER = 11987, 585
MEMBRANE, DAMAGE_CONTROL, REPAIRER, PLATE, AMMO = (
    11269,
    2048,
    26912,
    11279,
    212,
)
LOW, HIGH, CARGO = 11, 27, 5
AMAMAKE = 30002537
HASH = "9c92aa157f138da9b5a64abbd8225893f1b8b5f0"
FIT = """[Guardian, Guardian [FL33T]]
Multispectrum Energized Membrane II
1600mm Steel Plates II

Large Remote Armor Repairer II

Nanite Repair Paste x20
"""


def item(type_id, flag, quantity=1):
    return {
        "item_type_id": type_id,
        "flag": flag,
        "quantity_destroyed": quantity,
        "singleton": 0,
    }


AS_ASKED = [
    item(MEMBRANE, LOW),
    item(PLATE, LOW + 1),
    item(REPAIRER, HIGH),
    item(DAMAGE_CONTROL, CARGO),
]


class ClaimTestCase(TestCase):
    def setUp(self):
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        super().setUp()
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        ensure_onboarding_programs()
        program = OnboardingProgram.objects.get(pk=OnboardingProgramType.SRP)
        UserOnboardingAcknowledgment.objects.create(
            user=self.user,
            program=program,
            acknowledged_version=program.version,
        )
        alliance = Group.objects.create(name="Alliance")
        UserAffiliation.objects.create(
            user=self.user,
            affiliation=AffiliationType.objects.create(
                name="Alliance", group=alliance, priority=10, default=False
            ),
        )
        self.user.groups.add(alliance)
        SyncCommand().handle()
        add_user_permission(self.user, "add_evefleetshipreimbursement")
        clear_feature_cache()
        # The live kill report is cached per fleet instance.
        cache.clear()

        self.pilot = EveCharacter.objects.create(
            character_id=PILOT, character_name="Arda Vell", user=self.user
        )
        set_primary_character(self.user, self.pilot)
        self._types()
        self.fleet = make_test_fleet("Defend the ihub", self.user)
        self.lost_at = timezone.now().replace(microsecond=0) - timedelta(
            hours=3
        )
        self._run_fleet(self.lost_at)

    def _types(self):
        groups = {}
        for group_id, category_id in ((832, 6), (326, 7), (83, 8)):
            category, _ = EveCategory.objects.get_or_create(
                id=category_id,
                defaults={"name": str(category_id), "published": True},
            )
            groups[category_id], _ = EveGroup.objects.get_or_create(
                id=group_id,
                defaults={
                    "name": str(group_id),
                    "eve_category": category,
                    "published": True,
                },
            )
        for type_id, name, category_id in (
            (GUARDIAN, "Guardian", 6),
            (SLASHER, "Slasher", 6),
            (MEMBRANE, "Multispectrum Energized Membrane II", 7),
            (DAMAGE_CONTROL, "Damage Control II", 7),
            (REPAIRER, "Large Remote Armor Repairer II", 7),
            (PLATE, "1600mm Steel Plates II", 7),
            (AMMO, "Ammo", 8),
        ):
            EveType.objects.update_or_create(
                id=type_id,
                defaults={
                    "name": name,
                    "eve_group": groups[category_id],
                    "published": True,
                },
            )
        self.program = ShipReimbursementProgram.objects.create(
            eve_type_id=GUARDIAN
        )
        ShipReimbursementProgramAmount.objects.create(
            program=self.program, srp_value=300_000_000
        )

    def _run_fleet(self, around):
        self.instance = EveFleetInstance.objects.create(
            id=1260612315062, eve_fleet=self.fleet
        )
        self.instance_times(around)
        self.member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=self.instance,
            character_id=PILOT,
            character_name="Arda Vell",
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=GUARDIAN,
            ship_name="Guardian",
            solar_system_id=AMAMAKE,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )
        self.member_times(around)

    def instance_times(self, around):
        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            start_time=around - timedelta(hours=1),
            end_time=around + timedelta(hours=1),
        )

    def member_times(self, around):
        EveFleetInstanceMember.objects.filter(pk=self.member.pk).update(
            join_time=around - timedelta(hours=1),
            created_at=around - timedelta(hours=1),
            updated_at=around + timedelta(hours=1),
        )

    def lose(self, killmail_id=1, ship=GUARDIAN, at=None, items=None):
        at = at or self.lost_at
        victim = {
            "character_id": PILOT,
            "ship_type_id": ship,
            "items": AS_ASKED if items is None else items,
        }
        killmail = FeedKillmail.objects.create(
            killmail_id=killmail_id,
            hash=HASH,
            killmail_time=at,
            solar_system_id=AMAMAKE,
            victim_character_id=PILOT,
            victim_ship_type_id=ship,
            raw_killmail={"victim": victim},
        )
        self.esi_killmail(at, victim)
        return killmail

    def esi_killmail(self, at, victim):
        esi = patch("srp.helpers.EsiClient").start().return_value
        self.addCleanup(patch.stopall)
        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": victim,
                "killmail_time": at.isoformat(),
                "solar_system_id": AMAMAKE,
            },
        )
        esi.get_eve_type.return_value = EveType.objects.get(
            id=victim["ship_type_id"]
        )
        self.esi = esi

    def ask_for(self, eft=FIT):
        fitting = EveFitting.objects.create(
            name="Guardian [FL33T]", ship_id=GUARDIAN, eft_format=eft
        )
        EveFleetFitting.objects.create(
            eve_fleet=self.fleet,
            fitting=fitting,
            name=fitting.name,
            ship_id=GUARDIAN,
            role="support",
        )
        return fitting

    def request(self, method, path, body=None):
        return getattr(self.client, method)(
            f"/api/{path}",
            *([body] if body is not None else []),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def submit(self, killmail_id=1, **fields):
        return self.request(
            "post",
            "srp/v2/requests",
            {
                "external_killmail_link": (
                    f"https://zkillboard.com/kill/{killmail_id}/"
                ),
                "fleet_id": self.fleet.id,
                "comments": "Primary for their first volley.",
                **fields,
            },
        )

    def resolve(self, link="https://zkillboard.com/kill/1/", **fields):
        return self.request(
            "post",
            "srp/resolve-killmail",
            {"external_killmail_link": link, **fields},
        )

    def my_srp(self):
        return self.request("get", f"fleets/{self.fleet.id}/my-srp").json()


class SubmitClaimTestCase(ClaimTestCase):
    def test_claim_keeps_what_the_reviewer_checks(self):
        self.ask_for()
        self.lose(items=[item(DAMAGE_CONTROL, LOW), *AS_ASKED[1:]])

        response = self.submit()

        self.assertEqual(200, response.status_code, response.content)
        claim = EveFleetShipReimbursement.objects.get()
        self.assertEqual("Primary for their first volley.", claim.comments)
        self.assertEqual(self.lost_at, claim.killmail_time)
        self.assertEqual("different", claim.fit_check["status"])
        # The zKillboard link is stored as the ESI one reviewers' tools read.
        self.assertEqual(
            f"https://esi.evetech.net/killmails/1/{HASH}",
            claim.external_killmail_link,
        )
        self.assertEqual("different", response.json()["fit_check"]["status"])

    def test_what_happened_is_required(self):
        self.lose()
        for blank in (None, "", "   "):
            with self.subTest(comments=blank):
                response = self.submit(comments=blank)
                self.assertEqual(400, response.status_code)
                self.assertEqual(
                    "Say what happened.", response.json()["detail"]
                )
        self.assertFalse(EveFleetShipReimbursement.objects.exists())

    def test_what_happened_fits_the_column(self):
        self.lose()
        self.assertEqual(422, self.submit(comments="x" * 256).status_code)
        self.assertEqual(200, self.submit(comments="x" * 255).status_code)

    def test_a_loss_can_be_claimed_for_seven_days(self):
        now = timezone.now()
        for age, status in (
            (timedelta(days=7, minutes=1), 403),
            (timedelta(days=7) - timedelta(minutes=5), 200),
        ):
            with self.subTest(age=age):
                FeedKillmail.objects.all().delete()
                at = now - age
                self.instance_times(at)
                self.lose(at=at)
                response = self.submit()
                self.assertEqual(status, response.status_code)
                if status == 403:
                    self.assertIn("within 7 days", response.json()["detail"])

    def test_a_hull_set_to_zero_is_not_covered(self):
        ShipReimbursementProgramAmount.objects.create(
            program=self.program, srp_value=0
        )
        self.lose()
        self.assertEqual(403, self.submit().status_code)


class KillmailLinkTestCase(ClaimTestCase):
    def test_zkill_link_outside_the_feed_uses_the_pilots_killmails(self):
        self.lose().delete()
        EveCharacterKillmail.objects.create(
            id=1,
            killmail_id=1,
            killmail_hash="abc123",
            killmail_time=self.lost_at,
            solar_system_id=AMAMAKE,
            ship_type_id=GUARDIAN,
            attackers="[]",
            items="[]",
            character=EveCharacter.objects.get(character_id=PILOT),
        )
        self.assertEqual(200, self.resolve().status_code)
        self.esi.get_character_killmail.assert_called_once_with(1, "abc123")

    def test_zkill_link_we_have_not_seen_asks_for_the_esi_link(self):
        self.lose().delete()
        response = self.resolve()
        self.assertEqual(404, response.status_code)
        self.assertIn("ESI link", response.json()["detail"])

    def test_esi_links_of_every_age_are_read(self):
        self.lose()
        for version in ("", "latest/", "v1/"):
            link = f"https://esi.evetech.net/{version}killmails/1/{HASH}/"
            with self.subTest(link=link):
                self.assertEqual(200, self.resolve(link).status_code)

    def test_other_links_are_refused(self):
        for link in ("https://example.com/kill/1/", "", "zkillboard"):
            with self.subTest(link=link):
                self.assertEqual(400, self.resolve(link).status_code)


class ResolveForFleetTestCase(ClaimTestCase):
    def test_resolve_checks_the_loss_against_the_fleet(self):
        self.ask_for()
        self.lose()

        body = self.resolve(fleet_id=self.fleet.id).json()

        self.assertEqual(300_000_000, body["amount"])
        self.assertFalse(body["expired"])
        self.assertFalse(body["filed"])
        self.assertIsNone(body["fleet_check"]["problem"])
        self.assertTrue(body["fleet_check"]["in_fleet"])
        self.assertEqual("match", body["fleet_check"]["fit_check"]["status"])

    def test_resolve_says_why_a_loss_would_be_refused(self):
        self.lose()
        self.member.delete()
        body = self.resolve(fleet_id=self.fleet.id).json()
        self.assertEqual(
            "Character not in fleet", body["fleet_check"]["problem"]
        )
        self.assertFalse(body["fleet_check"]["in_fleet"])

    def test_resolve_without_a_fleet_has_no_fleet_check(self):
        self.lose()
        self.assertIsNone(self.resolve().json()["fleet_check"])

    def test_resolve_unknown_fleet(self):
        self.lose()
        self.assertEqual(404, self.resolve(fleet_id=987654).status_code)

    def test_resolve_says_a_loss_is_already_filed(self):
        self.lose()
        self.submit()
        self.assertTrue(self.resolve().json()["filed"])


class FitCheckTestCase(ClaimTestCase):
    def test_modules_leave_out_ammo_and_cargo(self):
        self.assertEqual(
            Counter({"Large Remote Armor Repairer II": 1}),
            killmail_modules(
                [
                    item(REPAIRER, HIGH),
                    item(AMMO, HIGH, 20),
                    item(AMMO, HIGH, 5),
                    item(DAMAGE_CONTROL, CARGO),
                    item(999999999, HIGH + 1),
                ]
            ),
        )

    def test_one_module_different(self):
        self.ask_for()
        check = check_fit(
            self.fleet,
            GUARDIAN,
            [item(DAMAGE_CONTROL, LOW), *AS_ASKED[1:]],
        )
        self.assertEqual("different", check["status"])
        self.assertEqual(
            [
                {
                    "type_id": MEMBRANE,
                    "name": "Multispectrum Energized Membrane II",
                    "quantity": 1,
                }
            ],
            check["missing"],
        )
        self.assertEqual(
            [DAMAGE_CONTROL], [row["type_id"] for row in check["extra"]]
        )

    def test_a_refit_of_the_fit_counts_as_the_fleets_fit(self):
        fitting = self.ask_for()
        EveFittingRefit.objects.create(
            base_fitting=fitting,
            name="Damage control",
            eft_format=FIT.replace(
                "Multispectrum Energized Membrane II", "Damage Control II"
            ),
        )
        check = check_fit(
            self.fleet,
            GUARDIAN,
            [item(DAMAGE_CONTROL, LOW), *AS_ASKED[1:]],
        )
        self.assertEqual("match", check["status"])

    def test_nothing_to_compare(self):
        self.assertIsNone(check_fit(None, GUARDIAN, AS_ASKED))
        self.assertIsNone(check_fit(self.fleet, GUARDIAN, AS_ASKED))
        self.ask_for()
        self.assertEqual(
            "not_listed", check_fit(self.fleet, SLASHER, [])["status"]
        )


class LossesTestCase(ClaimTestCase):
    def claim(self, killmail_id=1, **fields):
        return EveFleetShipReimbursement.objects.create(
            **{
                "fleet": self.fleet,
                "user": self.user,
                "external_killmail_link": "x",
                "killmail_id": killmail_id,
                "character_id": PILOT,
                "character_name": "Arda Vell",
                "primary_character_id": PILOT,
                "primary_character_name": "Arda Vell",
                "ship_type_id": GUARDIAN,
                "ship_name": "Guardian",
                "amount": 250_000_000,
                **fields,
            }
        )

    def test_available_loss_has_its_deadline(self):
        self.lose()
        (loss,) = self.my_srp()
        self.assertEqual("available", loss["status"])
        self.assertEqual(
            (self.lost_at + timedelta(days=7)).isoformat()[:19],
            loss["expires_at"][:19],
        )

    def test_every_answer(self):
        self.lose()
        decided = timezone.now()
        for fields, status, reason in (
            ({}, "pending", ""),
            (
                {"status": "approved", "approved_at": decided},
                "approved",
                "",
            ),
            (
                {
                    "status": "rejected",
                    "denied_at": decided,
                    "denial_reason": "Not in the fleet",
                },
                "rejected",
                "Not in the fleet",
            ),
            ({"status": "withdrawn"}, "available", ""),
        ):
            with self.subTest(status=status, fields=fields):
                EveFleetShipReimbursement.objects.all().delete()
                self.claim(**fields)
                (loss,) = self.my_srp()
                self.assertEqual(status, loss["status"])
                self.assertEqual(reason, loss["reason"])
                self.assertEqual(
                    status in ("approved", "rejected"),
                    loss["decided_at"] is not None,
                )

    def test_expired_and_not_covered(self):
        old = timezone.now() - timedelta(days=8)
        self.instance_times(old)
        self.member_times(old)
        self.lose(at=old)
        self.lose(killmail_id=2, ship=SLASHER, at=old)
        self.assertEqual(
            {1: "expired", 2: "not_covered"},
            {loss["killmail_id"]: loss["status"] for loss in self.my_srp()},
        )

    def test_a_claim_the_feed_missed_still_shows(self):
        self.claim(killmail_id=77, status="rejected", denial_reason="No")
        (loss,) = self.my_srp()
        self.assertEqual(
            (77, "rejected"), (loss["killmail_id"], loss["status"])
        )

    def test_claimable_losses_across_fleets(self):
        self.lose()
        self.lose(killmail_id=2, ship=SLASHER)
        (loss,) = self.request("get", "srp/losses").json()
        self.assertEqual(1, loss["killmail_id"])
        self.assertEqual(self.fleet.id, loss["fleet_id"])
        self.assertEqual(self.fleet.objective, loss["fleet_objective"])

    def test_claimable_losses_leave_out_claimed_and_expired(self):
        self.lose()
        self.claim()
        self.assertEqual([], self.request("get", "srp/losses").json())
        EveFleetShipReimbursement.objects.all().delete()
        FeedKillmail.objects.update(
            killmail_time=timezone.now() - timedelta(days=8)
        )
        self.assertEqual([], self.request("get", "srp/losses").json())

    def test_claimable_losses_need_srp_access(self):
        self.user.user_permissions.clear()
        clear_feature_cache()
        self.assertEqual(403, self.request("get", "srp/losses").status_code)


class BreakTheClaimTestCase(ClaimTestCase):
    def esi_by_id(self, *killmails):
        """Answer ESI with the killmail asked for, not the last one lost."""
        by_id = {
            killmail.killmail_id: EsiResponse(
                response_code=200,
                data={
                    "victim": killmail.raw_killmail["victim"],
                    "killmail_time": killmail.killmail_time.isoformat(),
                    "solar_system_id": AMAMAKE,
                },
            )
            for killmail in killmails
        }
        self.esi.get_character_killmail.side_effect = (
            lambda killmail_id, _hash: by_id[killmail_id]
        )

    def sign_in_as_another(self):
        """A second pilot with SRP access, outside the loss."""
        other = User.objects.create(username="other")
        program = OnboardingProgram.objects.get(pk=OnboardingProgramType.SRP)
        UserOnboardingAcknowledgment.objects.create(
            user=other,
            program=program,
            acknowledged_version=program.version,
        )
        other.groups.add(Group.objects.get(name="Alliance"))
        add_user_permission(other, "add_evefleetshipreimbursement")
        clear_feature_cache()
        self.token = make_token(other)
        return other

    def test_another_pilot_cannot_see_or_claim_my_loss(self):
        self.lose()
        other = self.sign_in_as_another()
        for character in (False, True):
            with self.subTest(has_character=character):
                if character:
                    set_primary_character(
                        other,
                        EveCharacter.objects.create(
                            character_id=555,
                            character_name="Other",
                            user=other,
                        ),
                    )
                self.assertEqual([], self.request("get", "srp/losses").json())
                response = self.request(
                    "get", f"fleets/{self.fleet.id}/my-srp"
                )
                if response.status_code == 200:
                    self.assertEqual([], response.json())
                else:
                    self.assertIn(response.status_code, (403, 404))
                self.assertIn(self.submit().status_code, (400, 403, 404))
        self.assertFalse(EveFleetShipReimbursement.objects.exists())

    def test_a_private_fleet_stays_hidden_from_the_uninvited(self):
        self.lose()
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        self.sign_in_as_another()
        self.assertIn(
            self.request("get", f"fleets/{self.fleet.id}/my-srp").status_code,
            (403, 404),
        )
        response = self.resolve(fleet_id=self.fleet.id)
        self.assertNotIn(self.fleet.description, response.content.decode())

    def test_an_allied_fleet_without_srp_offers_nothing(self):
        self.lose()
        EveFleet.objects.filter(pk=self.fleet.pk).update(ally_fleet=True)
        self.assertEqual([], self.request("get", "srp/losses").json())
        self.assertNotIn(
            "available", [loss["status"] for loss in self.my_srp()]
        )
        self.assertEqual(403, self.submit().status_code)
        body = self.resolve(fleet_id=self.fleet.id).json()
        self.assertTrue(body["fleet_check"]["problem"])

    def test_alts_and_repeat_hulls_are_each_claimable(self):
        alt = EveCharacter.objects.create(
            character_id=PILOT + 1, character_name="Alt", user=self.user
        )
        EveFleetInstanceMember.objects.create(
            eve_fleet_instance=self.instance,
            character_id=alt.character_id,
            character_name="Alt",
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=GUARDIAN,
            ship_name="Guardian",
            solar_system_id=AMAMAKE,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )
        EveFleetInstanceMember.objects.filter(character_id=PILOT + 1).update(
            join_time=self.lost_at - timedelta(hours=1),
            created_at=self.lost_at - timedelta(hours=1),
            updated_at=self.lost_at + timedelta(hours=1),
        )
        first = self.lose()
        second = self.lose(
            killmail_id=2, at=self.lost_at + timedelta(minutes=10)
        )
        third = self.lose(killmail_id=3)
        third.victim_character_id = alt.character_id
        third.raw_killmail["victim"]["character_id"] = alt.character_id
        third.save()
        self.esi_by_id(first, second, third)

        losses = self.request("get", "srp/losses").json()
        self.assertEqual({1, 2, 3}, {loss["killmail_id"] for loss in losses})
        for killmail_id in (1, 2, 3):
            with self.subTest(killmail_id=killmail_id):
                response = self.submit(killmail_id)
                self.assertEqual(200, response.status_code, response.content)
        self.assertEqual([], self.request("get", "srp/losses").json())

    def test_the_same_loss_is_filed_once(self):
        self.lose()
        self.assertEqual(200, self.submit().status_code)
        for link in (
            "https://zkillboard.com/kill/1/",
            f"https://esi.evetech.net/killmails/1/{HASH}",
        ):
            with self.subTest(link=link):
                response = self.submit(external_killmail_link=link)
                self.assertNotEqual(200, response.status_code)
        self.assertEqual(1, EveFleetShipReimbursement.objects.count())

    def test_a_withdrawn_or_rejected_claim_can_be_filed_again(self):
        self.lose()
        self.submit()
        for status in ("withdrawn", "rejected"):
            with self.subTest(status=status):
                EveFleetShipReimbursement.objects.update(status=status)
                response = self.submit(comments="Second try.")
                self.assertEqual(200, response.status_code, response.content)
                (loss,) = self.my_srp()
                self.assertEqual("pending", loss["status"])

    def test_a_loss_submitted_again_is_approved_once(self):
        self.lose()
        first = self.submit().json()["id"]
        EveFleetShipReimbursement.objects.update(status="rejected")
        second = self.submit(comments="Second try.").json()["id"]
        srp_team = User.objects.create_superuser("srp-team")
        program = OnboardingProgram.objects.get(pk=OnboardingProgramType.SRP)
        UserOnboardingAcknowledgment.objects.create(
            user=srp_team,
            program=program,
            acknowledged_version=program.version,
        )
        self.token = make_token(srp_team)
        claims = EveFleetShipReimbursement.objects

        def approve():
            with patch(
                "srp.endpoints.requests.patch_request."
                "send_decision_notification"
            ):
                return self.request(
                    "patch", f"srp/{first}", {"status": "approved"}
                )

        for waiting in ("pending", "approved"):
            claims.filter(id=second).update(status=waiting)
            with self.subTest(other_claim=waiting):
                self.assertEqual(400, approve().status_code)
        # Without another claim, a rejection can be undone.
        claims.filter(id=second).update(status="withdrawn")
        response = approve()
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual("approved", claims.get(id=first).status)

    def test_a_killmail_without_items_can_be_claimed(self):
        self.ask_for()
        killmail = self.lose(items=[])
        del killmail.raw_killmail["victim"]["items"]
        killmail.save()
        self.esi_killmail(self.lost_at, killmail.raw_killmail["victim"])
        self.assertEqual(200, self.resolve(fleet_id=self.fleet.id).status_code)
        response = self.submit()
        self.assertEqual(200, response.status_code, response.content)

    def test_the_seven_day_edge_reads_the_same_everywhere(self):
        self.lose()
        edge = self.lost_at + timedelta(days=7)
        for now, open_ in (
            (edge + timedelta(seconds=1), False),
            (edge - timedelta(seconds=1), True),
        ):
            with self.subTest(open=open_), patch(
                "django.utils.timezone.now", return_value=now
            ):
                (loss,) = self.my_srp()
                self.assertEqual(
                    "available" if open_ else "expired", loss["status"]
                )
                self.assertEqual(
                    open_, bool(self.request("get", "srp/losses").json())
                )
                self.assertEqual(not open_, self.resolve().json()["expired"])
                self.assertEqual(
                    200 if open_ else 403, self.submit().status_code
                )

    def test_a_loss_on_a_fleet_still_running_can_be_claimed(self):
        EveFleet.objects.filter(pk=self.fleet.pk).update(status="active")
        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            end_time=None
        )
        self.lose()
        (loss,) = self.my_srp()
        self.assertEqual("available", loss["status"])
        self.assertEqual(200, self.submit().status_code)

    def test_without_srp_onboarding_nothing_is_filed(self):
        self.lose()
        UserOnboardingAcknowledgment.objects.all().delete()
        clear_feature_cache()
        self.assertEqual(403, self.submit().status_code)
        self.assertFalse(EveFleetShipReimbursement.objects.exists())

"""The Ship Reimbursement page: fleet role cards, the share SRP covers and
what each pilot has been paid (#3862)."""

import importlib
from datetime import timedelta
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import Group, User
from django.db.models import signals
from django.test import SimpleTestCase
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import make_token
from eveonline.models import EveCharacter
from fittings.models import EveFitting
from groups.helpers.feature_access import clear_feature_cache
from intel.capitals.zkill import ZkillThrottled, ZkillUnavailable
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)
from onboarding.seed import ensure_onboarding_programs
from srp.coverage import covered_percent, refresh_typical_values
from srp.models import (
    EveFleetShipReimbursement,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from srp.tasks import refresh_srp_coverage
from users.helpers import add_user_permission

GUARDIAN, ONEIROS, NESTOR, RAPIER, PLATE = 11987, 11989, 33472, 11963, 11279


class CoveredPercentTestCase(SimpleTestCase):
    def test_nearest_five_and_at_most_100(self):
        self.assertEqual(55, covered_percent(450, 788))
        self.assertEqual(100, covered_percent(400, 337))
        self.assertEqual(5, covered_percent(1, 1000))

    def test_nothing_to_say_without_a_value_or_an_amount(self):
        self.assertIsNone(covered_percent(450, None))
        self.assertIsNone(covered_percent(0, 788))


class SrpOverviewTestCase(TestCase):
    def setUp(self):
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        super().setUp()
        ensure_onboarding_programs()
        self._acknowledge()
        for codename in (
            "view_evefleetshipreimbursement",
            "add_evefleetshipreimbursement",
        ):
            add_user_permission(self.user, codename)
        clear_feature_cache()

        ships = EveCategory.objects.create(id=6, name="Ship", published=True)
        self.groups = {
            name: EveGroup.objects.create(
                id=group_id, name=name, eve_category=ships, published=True
            )
            for group_id, name in (
                (832, "Logistics"),
                (27, "Battleship"),
                (833, "Force Recon Ship"),
            )
        }
        self.guardian = self._program(GUARDIAN, "Guardian", "Logistics", 300)
        self.oneiros = self._program(ONEIROS, "Oneiros", "Logistics", 175)

    def _acknowledge(self):
        program = OnboardingProgram.objects.get(pk=OnboardingProgramType.SRP)
        UserOnboardingAcknowledgment.objects.create(
            user=self.user,
            program=program,
            acknowledged_version=program.version,
        )

    def _type(self, type_id, name, group):
        return EveType.objects.create(
            id=type_id, name=name, eve_group=self.groups[group], published=True
        )

    def _program(self, type_id, name, group, amount, **values):
        program = ShipReimbursementProgram.objects.create(
            eve_type=self._type(type_id, name, group), **values
        )
        ShipReimbursementProgramAmount.objects.create(
            program=program, srp_value=amount
        )
        return program

    def _claim(self, amount, status="approved", **values):
        days_ago = values.pop("days_ago", 1)
        claim = EveFleetShipReimbursement.objects.create(
            **{
                "external_killmail_link": "x",
                "status": status,
                "killmail_id": EveFleetShipReimbursement.objects.count() + 1,
                "character_id": 1,
                "character_name": "Pilot",
                "primary_character_id": 1,
                "primary_character_name": "Pilot",
                "amount": amount,
                "ship_name": "Guardian",
                "ship_type_id": GUARDIAN,
                "user": self.user,
                **values,
            }
        )
        EveFleetShipReimbursement.objects.filter(pk=claim.pk).update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )

    def _others(self, *amounts, **values):
        for number, amount in enumerate(amounts):
            user, _ = User.objects.get_or_create(username=f"pilot-{number}")
            self._claim(amount, user=user, **values)

    def _get(self, name):
        response = self.client.get(
            f"/api/srp/stats/{name}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    # The role cards

    def test_a_card_lists_its_ships_and_the_share_covered(self):
        ShipReimbursementProgram.objects.filter(pk=self.guardian.pk).update(
            typical_value=330
        )
        ShipReimbursementProgram.objects.filter(pk=self.oneiros.pk).update(
            typical_value=220
        )
        (card,) = self._get("roles")
        self.assertEqual("remote-repair", card["role"])
        self.assertEqual(85, card["covered_percent"])
        self.assertEqual(
            [
                {
                    "type_id": GUARDIAN,
                    "name": "Guardian",
                    "amount": 300,
                    "covered_percent": 90,
                },
                {
                    "type_id": ONEIROS,
                    "name": "Oneiros",
                    "amount": 175,
                    "covered_percent": 80,
                },
            ],
            card["ships"],
        )

    def test_a_ship_of_unknown_value_has_no_share(self):
        (card,) = self._get("roles")
        self.assertIsNone(card["covered_percent"])
        self.assertIsNone(card["ships"][0]["covered_percent"])

    def test_a_ship_srp_stopped_paying_for_is_left_out(self):
        ShipReimbursementProgramAmount.objects.create(
            program=self.oneiros, srp_value=0
        )
        (card,) = self._get("roles")
        self.assertEqual(
            ["Guardian"], [ship["name"] for ship in card["ships"]]
        )

    def test_isk_of_each_period_counts_decided_claims_only(self):
        self._claim(300)
        self._claim(175, ship_type_id=ONEIROS, days_ago=91)
        self._claim(20, "rejected")
        self._claim(1000, "pending")
        self._claim(1000, "withdrawn")
        self._claim(1000, ship_type_id=RAPIER)
        (card,) = self._get("roles")
        self.assertEqual({"approved": 300, "rejected": 20}, card["recent"])
        self.assertEqual({"approved": 475, "rejected": 20}, card["all_time"])

    def test_cards_come_in_the_pages_order(self):
        self._program(RAPIER, "Rapier", "Force Recon Ship", 200)
        self._program(
            NESTOR, "Nestor", "Battleship", 2250, fleet_role="damage"
        )
        self.assertEqual(
            ["damage", "remote-repair", "cynos"],
            [card["role"] for card in self._get("roles")],
        )

    def test_cards_and_totals_need_the_terms_read(self):
        UserOnboardingAcknowledgment.objects.all().delete()
        for name in ("roles", "mine"):
            response = self.client.get(
                f"/api/srp/stats/{name}",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
            self.assertEqual(403, response.status_code)

    def test_cards_and_totals_need_srp_access(self):
        self.user.user_permissions.clear()
        clear_feature_cache()
        for name in ("roles", "mine"):
            response = self.client.get(
                f"/api/srp/stats/{name}",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
            self.assertEqual(403, response.status_code)

    def test_migration_places_ships_their_class_does_not_tell(self):
        nestor = self._program(NESTOR, "Nestor", "Battleship", 2250)
        migration = importlib.import_module(
            "srp.migrations.0026_fleet_role_and_typical_value"
        )
        migration.set_fleet_roles(apps, None)
        nestor.refresh_from_db()
        self.guardian.refresh_from_db()
        self.assertEqual("fleet-disruption", nestor.fleet_role)
        self.assertEqual("", self.guardian.fleet_role)

    # A pilot's own totals

    def test_totals_beside_the_average_pilot(self):
        self._claim(200)
        self._claim(50, "rejected")
        self._claim(400, days_ago=200)
        self._others(100, 100, 100, 500)
        mine = self._get("mine")
        self.assertEqual(
            {
                "paid": 200,
                "approved": 1,
                "rejected": 1,
                "average_paid": 200,
                "more_than_percent": 75,
            },
            mine["recent"],
        )
        self.assertEqual(600, mine["all_time"]["paid"])
        self.assertEqual(100, mine["all_time"]["more_than_percent"])

    def test_a_pilot_with_no_claims_sees_the_average_only(self):
        self._others(100, 100, 100, 100, 600)
        self.assertEqual(
            {
                "paid": 0,
                "approved": 0,
                "rejected": 0,
                "average_paid": 200,
                "more_than_percent": None,
            },
            self._get("mine")["recent"],
        )

    def test_too_few_pilots_give_no_average(self):
        self._claim(200)
        self._others(100, 100, 100)
        recent = self._get("mine")["recent"]
        self.assertIsNone(recent["average_paid"])
        self.assertIsNone(recent["more_than_percent"])

    def test_claims_from_before_accounts_count_by_main_character(self):
        EveCharacter.objects.create(
            character_id=77, character_name="Arda Vell", user=self.user
        )
        self._claim(200)
        self._claim(300, user=None, primary_character_id=77)
        self._claim(900, user=None, primary_character_id=78)
        self.assertEqual(500, self._get("mine")["recent"]["paid"])

    def test_a_rejected_claim_approved_later_is_only_an_approved_one(self):
        self._claim(300, status="rejected", killmail_id=900)
        self._claim(300, killmail_id=900)
        mine = self._get("mine")["recent"]
        self.assertEqual((1, 0), (mine["approved"], mine["rejected"]))
        self.assertEqual(
            {"approved": 300, "rejected": 0}, self._get("roles")[0]["recent"]
        )

    # What a ship is worth

    def _losses(self, *values, days_ago=1):
        lost_at = timezone.now() - timedelta(days=days_ago)
        return [
            {
                "killmail_time": lost_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "victim": {},
                "zkb": {"totalValue": value},
            }
            for value in values
        ]

    def _refresh(self, by_type, **kwargs):
        def fetch_page(path):
            answer = by_type.get(int(path.rsplit("/", 1)[1]), [])
            if isinstance(answer, Exception):
                raise answer
            return answer

        with patch("srp.coverage.fetch_page", side_effect=fetch_page) as fetch:
            updated = refresh_typical_values(**kwargs)
        self.guardian.refresh_from_db()
        self.oneiros.refresh_from_db()
        return updated, fetch

    def _fit(self):
        self._type(PLATE, "1600mm Steel Plates II", "Battleship")
        EveFitting.objects.create(
            name="Guardian [FL33T]",
            ship_id=GUARDIAN,
            eft_format=(
                "[Guardian, Guardian [FL33T]]\n1600mm Steel Plates II\n"
            ),
        )

    def test_average_of_our_losses_in_180_days(self):
        self._refresh(
            {
                GUARDIAN: self._losses(300, 330, 360)
                + self._losses(9000, days_ago=181)
            }
        )
        self.assertEqual(330, self.guardian.typical_value)

    def test_too_few_losses_use_the_price_of_our_fit(self):
        self._fit()
        with patch(
            "srp.coverage.jita_sell_prices_by_type_id",
            return_value={GUARDIAN: 200, PLATE: 20},
        ):
            self._refresh({GUARDIAN: self._losses(900, 900)})
        self.assertEqual(220, self.guardian.typical_value)

    def test_a_fit_with_an_unpriced_part_is_not_used(self):
        self._fit()
        with patch(
            "srp.coverage.jita_sell_prices_by_type_id",
            return_value={PLATE: 20},
        ):
            self._refresh({GUARDIAN: self._losses(900, 700)})
        self.assertEqual(800, self.guardian.typical_value)

    def test_a_ship_is_asked_for_once_a_week(self):
        updated, fetch = self._refresh({GUARDIAN: self._losses(1, 2, 3)})
        self.assertEqual((2, 2), (updated, fetch.call_count))
        self.assertIsNone(self.oneiros.typical_value)
        updated, fetch = self._refresh({})
        self.assertEqual((0, 0), (updated, fetch.call_count))
        ShipReimbursementProgram.objects.filter(pk=self.oneiros.pk).update(
            typical_value_at=timezone.now() - timedelta(days=8)
        )
        self.assertEqual(1, self._refresh({})[0])

    def test_a_failed_read_keeps_the_value_and_waits_for_the_next_run(self):
        ShipReimbursementProgram.objects.filter(pk=self.guardian.pk).update(
            typical_value=330
        )
        updated, _ = self._refresh(
            {
                GUARDIAN: ZkillUnavailable("down"),
                ONEIROS: self._losses(200, 200, 200),
            }
        )
        self.assertEqual(1, updated)
        self.assertEqual(330, self.guardian.typical_value)
        self.assertIsNone(self.guardian.typical_value_at)
        self.assertEqual(200, self.oneiros.typical_value)

    def test_a_limit_ends_the_run(self):
        updated, fetch = self._refresh({GUARDIAN: ZkillThrottled("429")})
        self.assertEqual((0, 1), (updated, fetch.call_count))

    def test_an_outage_ends_the_run_after_three_ships(self):
        for type_id, name in ((9001, "One"), (9002, "Two")):
            self._program(type_id, name, "Logistics", 100)
        _, fetch = self._refresh(
            {
                type_id: ZkillUnavailable("down")
                for type_id in (GUARDIAN, ONEIROS, 9001, 9002)
            }
        )
        self.assertEqual(3, fetch.call_count)

    def test_a_ship_that_breaks_leaves_the_others(self):
        updated, _ = self._refresh(
            {
                GUARDIAN: ValueError("odd"),
                ONEIROS: self._losses(200, 200, 200),
            }
        )
        self.assertEqual(1, updated)
        self.assertEqual(200, self.oneiros.typical_value)

    def test_a_value_stays_when_nothing_new_is_known(self):
        ShipReimbursementProgram.objects.filter(pk=self.guardian.pk).update(
            typical_value=330
        )
        self._refresh({})
        self.assertEqual(330, self.guardian.typical_value)
        self.assertIsNotNone(self.guardian.typical_value_at)

    def test_the_task_refreshes(self):
        with patch(
            "srp.coverage.fetch_page", return_value=self._losses(1, 2, 3)
        ):
            refresh_srp_coverage()
        self.guardian.refresh_from_db()
        self.assertEqual(2, self.guardian.typical_value)

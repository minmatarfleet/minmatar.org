"""The Mining group's month: figures per pilot and the top lists."""

from datetime import date, datetime, timezone as dt_timezone

from django.contrib.auth.models import User
from esi.models import Scope, Token
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackLedgerEntry,
)
from eveonline.helpers.corporations.mining_activity import SCOPE_MINING
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
)
from eveonline.models.characters import EveCharacterMiningEntry, EvePlayer
from eveonline.tests.helpers.test_corporation_public_summary import (
    _disconnect_external_signals,
)
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember
from tribes.helpers.mining_month import month_figures, top_lists
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipCharacter,
)

DECEMBER = date(2026, 12, 1)
TODAY = date(2026, 12, 25)


def at(month, day, hour=12, year=2026):
    return datetime(year, month, day, hour, tzinfo=dt_timezone.utc)


class MiningMonthFixtures(TestCase):
    """A Mining group with helpers to add pilots, ore, fleets and sales."""

    def setUp(self):
        _disconnect_external_signals()
        super().setUp()
        self.group = TribeGroup.objects.create(
            tribe=Tribe.objects.create(name="Supply", slug="supply"),
            name="Mining",
            code="supply.mining",
        )
        ore = EveGroup.objects.create(
            id=462,
            name="Veldspar",
            published=True,
            eve_category=EveCategory.objects.create(
                id=25, name="Asteroid", published=True
            ),
        )
        # 1 m³ per unit, so quantities below read as m³.
        self.ore = EveType.objects.create(
            id=1230, name="Veldspar", volume=1, eve_group=ore, published=True
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID, name="M-EXC", ticker="M-EXC"
        )
        self._next_id = 9000

    def _id(self):
        self._next_id += 1
        return self._next_id

    def character(self, user, name, *, scope=True):
        character_id = self._id()
        token = None
        if scope:
            token = Token.objects.create(
                character_id=character_id, user=user, character_name=name
            )
            token.scopes.add(
                Scope.objects.get_or_create(name=SCOPE_MINING[0])[0]
            )
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            user=user,
            token=token,
        )

    def pilot(self, name, *, scope=True, status="active"):
        user = User.objects.create_user(username=name)
        main = self.character(user, name, scope=scope)
        EvePlayer.objects.create(
            user=user, primary_character=main, nickname=name
        )
        membership = TribeGroupMembership.objects.create(
            tribe_group=self.group, user=user, status=status
        )
        TribeGroupMembershipCharacter.objects.create(
            membership=membership, character=main
        )
        return user, main, membership

    def mined(self, character, quantity, day: date):
        EveCharacterMiningEntry.objects.create(
            character=character,
            eve_type=self.ore,
            date=day,
            quantity=quantity,
            solar_system_id=30000001 + self._id() % 1000,
        )

    def fleet(self, user, start, *, members=(), **fields):
        fleet = EveFleet.objects.create(
            created_by=user,
            start_time=start,
            host_group=fields.pop("host_group", self.group),
            type="non_strategic",
            status=fields.pop("status", "complete"),
            **fields,
        )
        if members:
            instance = EveFleetInstance.objects.create(
                id=self._id(), eve_fleet=fleet
            )
            for character in members:
                EveFleetInstanceMember.objects.create(
                    eve_fleet_instance=instance,
                    character_id=character.character_id,
                    character_name=character.character_name,
                    ship_type_id=1,
                    solar_system_id=1,
                    squad_id=1,
                    wing_id=1,
                )
        return fleet

    def sold(self, character, quantity, completed, status="finished"):
        contract_id = self._id()
        EveCorporationContract.objects.create(
            contract_id=contract_id,
            corporation=self.corporation,
            type=BUYBACK_CONTRACT_TYPE,
            status=status,
            issuer_id=character.character_id,
            assignee_id=BUYBACK_CORPORATION_ID,
            price=1,
            date_issued=completed,
            date_completed=completed,
        )
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            counterparty_id=character.character_id,
            eve_type=self.ore,
            quantity=quantity,
            occurred_at=completed,
            source_id=f"{contract_id}:{self.ore.id}",
        )


class MonthFiguresTest(MiningMonthFixtures):
    def test_counts_only_added_characters(self):
        user, main, _ = self.pilot("Vex")
        alt = self.character(user, "Vex Alt")
        self.mined(main, 100, date(2026, 12, 3))
        self.mined(alt, 900, date(2026, 12, 3))
        figures = month_figures(self.group, DECEMBER, TODAY)
        pilot = figures["pilots"][user.pk]
        self.assertEqual(100, pilot["mined_m3"])
        self.assertEqual(100, figures["total_m3"])
        self.assertEqual(
            (1, 2, ["Vex Alt"]),
            (
                pilot["characters_counted"],
                pilot["characters_total"],
                pilot["uncounted_names"],
            ),
        )

    def test_alts_fold_into_one_pilot(self):
        user, main, membership = self.pilot("Vex")
        alt = self.character(user, "Vex Alt")
        TribeGroupMembershipCharacter.objects.create(
            membership=membership, character=alt
        )
        self.mined(main, 100, date(2026, 12, 3))
        self.mined(alt, 50, date(2026, 12, 4))
        figures = month_figures(self.group, DECEMBER, TODAY)
        self.assertEqual([user.pk], list(figures["pilots"]))
        self.assertEqual(150, figures["pilots"][user.pk]["mined_m3"])
        self.assertEqual("Vex", figures["pilots"][user.pk]["name"])

    def test_same_days_comparison(self):
        user, main, _ = self.pilot("Vex")
        self.mined(main, 100, date(2026, 11, 25))
        self.mined(main, 40, date(2026, 11, 26))
        figures = month_figures(self.group, DECEMBER, TODAY)
        pilot = figures["pilots"][user.pk]
        self.assertEqual(100, pilot["previous_same_days_m3"])
        self.assertEqual(140, pilot["previous_m3"])
        self.assertEqual(100, figures["same_days_previous_m3"])

    def test_a_finished_month_compares_whole_months(self):
        user, main, _ = self.pilot("Vex")
        self.mined(main, 70, date(2026, 10, 31))
        figures = month_figures(self.group, date(2026, 11, 1), TODAY)
        self.assertEqual(
            70, figures["pilots"][user.pk]["previous_same_days_m3"]
        )
        self.assertEqual("2026-11-30", figures["as_of"])

    def test_first_day_is_all_zero(self):
        user, _, _ = self.pilot("Vex")
        figures = month_figures(self.group, DECEMBER, DECEMBER)
        self.assertEqual(0, figures["total_m3"])
        self.assertEqual(0, figures["pilots"][user.pk]["mined_m3"])
        self.assertEqual(
            {
                "mined": [],
                "buyback": [],
                "fleets_led": [],
                "improved": [],
                "first_fleet": [],
            },
            top_lists(figures["pilots"]),
        )

    def test_january_previous_is_december(self):
        user, main, _ = self.pilot("Vex")
        self.mined(main, 30, date(2026, 12, 2))
        figures = month_figures(self.group, date(2027, 1, 1), date(2027, 1, 5))
        self.assertEqual(30, figures["pilots"][user.pk]["previous_m3"])
        self.assertEqual("2027-01", figures["month"])

    def test_no_scope_pilot_has_no_access_and_is_not_listed(self):
        user, main, _ = self.pilot("Vex", scope=False)
        self.mined(main, 100, date(2026, 12, 3))
        figures = month_figures(self.group, DECEMBER, TODAY)
        self.assertFalse(figures["pilots"][user.pk]["has_mining_access"])
        self.assertEqual([], top_lists(figures["pilots"])["mined"])

    def test_buyback_is_m3_of_finished_contracts(self):
        user, main, _ = self.pilot("Vex")
        self.sold(main, 500, at(12, 10))
        self.sold(main, 900, at(12, 11), status="outstanding")
        self.sold(main, 70, at(11, 30, 23))
        figures = month_figures(self.group, DECEMBER, TODAY)
        self.assertEqual(500, figures["pilots"][user.pk]["buyback_m3"])

    def test_improved_needs_both_months(self):
        better, better_main, _ = self.pilot("Better")
        _, new_main, _ = self.pilot("New")
        _, worse_main, _ = self.pilot("Worse")
        self.mined(better_main, 10, date(2026, 11, 2))
        self.mined(better_main, 60, date(2026, 12, 2))
        self.mined(new_main, 500, date(2026, 12, 2))
        self.mined(worse_main, 90, date(2026, 11, 2))
        self.mined(worse_main, 20, date(2026, 12, 2))
        figures = month_figures(self.group, DECEMBER, TODAY)
        improved = top_lists(figures["pilots"])["improved"]
        self.assertEqual(
            [(better.pk, 50)], [(r["user_id"], r["value"]) for r in improved]
        )

    def test_led_and_joined_fleets(self):
        leader, leader_main, _ = self.pilot("Leader")
        joiner, joiner_main, _ = self.pilot("Joiner")
        self.fleet(leader, at(12, 2), members=[leader_main, joiner_main])
        self.fleet(leader, at(12, 3), status="cancelled")
        self.fleet(leader, at(12, 28), status="pending")
        self.fleet(leader, at(12, 4), host_group=None)
        figures = month_figures(self.group, DECEMBER, TODAY)
        self.assertEqual(1, figures["pilots"][leader.pk]["fleets_led"])
        self.assertEqual(1, figures["pilots"][joiner.pk]["fleets_joined"])
        self.assertEqual(0, figures["pilots"][joiner.pk]["fleets_led"])

    def test_first_fleet_ever_only(self):
        leader, _, _ = self.pilot("Leader")
        old, old_main, _ = self.pilot("Old")
        new, new_main, _ = self.pilot("New")
        self.fleet(leader, at(11, 2), members=[old_main])
        self.fleet(leader, at(12, 2), members=[old_main, new_main])
        figures = month_figures(self.group, DECEMBER, TODAY)
        self.assertIsNone(figures["pilots"][old.pk]["first_fleet_on"])
        self.assertEqual(
            [(new.pk, "2026-12-02")],
            [
                (r["user_id"], r["value"])
                for r in top_lists(figures["pilots"])["first_fleet"]
            ],
        )

    def test_next_fleet_and_next_open_fleet(self):
        leader, _, _ = self.pilot("Leader")
        closed = self.fleet(leader, at(12, 26), status="pending")
        opened = self.fleet(
            leader, at(12, 27), status="pending", open_to_alliance=True
        )
        self.fleet(leader, at(12, 25, 23), status="cancelled")
        figures = month_figures(self.group, DECEMBER, TODAY, now=at(12, 25))
        self.assertEqual(closed.pk, figures["next_fleet"]["id"])
        self.assertEqual("Leader", figures["next_fleet"]["fc_name"])
        self.assertEqual(opened.pk, figures["next_open_fleet"]["id"])

    def test_a_fleet_that_has_not_started_counts_for_nobody(self):
        leader, main, _ = self.pilot("Leader")
        self.fleet(leader, at(12, 25, 20), members=[main], status="pending")
        pilot = month_figures(self.group, DECEMBER, TODAY, now=at(12, 25, 12))[
            "pilots"
        ][leader.pk]
        self.assertEqual(
            (0, 0, None),
            (
                pilot["fleets_led"],
                pilot["fleets_joined"],
                pilot["first_fleet_on"],
            ),
        )

    def test_added_character_without_mining_access_is_the_one_to_fix(self):
        user, main, membership = self.pilot("Vex", scope=False)
        figures = month_figures(self.group, DECEMBER, TODAY)
        self.assertEqual(
            main.character_id,
            figures["pilots"][user.pk]["grant_character_id"],
        )
        main.delete()
        alt = self.character(user, "Alt", scope=False)
        TribeGroupMembershipCharacter.objects.create(
            membership=membership, character=alt
        )
        scoped = self.character(user, "Main Two")
        TribeGroupMembershipCharacter.objects.create(
            membership=membership, character=scoped
        )
        pilot = month_figures(self.group, DECEMBER, TODAY)["pilots"][user.pk]
        self.assertTrue(pilot["has_mining_access"])
        self.assertEqual(alt.character_id, pilot["grant_character_id"])
        self.assertEqual(
            (1, 2),
            (pilot["characters_counted"], pilot["characters_total"]),
        )

    def test_member_with_no_added_character_gets_no_grant(self):
        user, _, membership = self.pilot("Vex")
        TribeGroupMembershipCharacter.objects.filter(
            membership=membership
        ).delete()
        pilot = month_figures(self.group, DECEMBER, TODAY)["pilots"][user.pk]
        self.assertIsNone(pilot["grant_character_id"])

    def test_pilot_without_a_main_still_has_a_name(self):
        user, _, _ = self.pilot("Nomain")
        EvePlayer.objects.filter(user=user).delete()
        pilot = month_figures(self.group, DECEMBER, TODAY)["pilots"][user.pk]
        self.assertEqual("Nomain", pilot["name"])

    def test_inactive_members_are_left_out(self):
        self.pilot("Pending", status="pending")
        figures = month_figures(self.group, DECEMBER, TODAY)
        self.assertEqual({}, figures["pilots"])

    def test_lists_rank_by_value_then_name(self):
        _, b_main, _ = self.pilot("Bravo")
        _, a_main, _ = self.pilot("Alpha")
        _, c_main, _ = self.pilot("Charlie")
        self.mined(b_main, 10, date(2026, 12, 2))
        self.mined(a_main, 10, date(2026, 12, 2))
        self.mined(c_main, 99, date(2026, 12, 2))
        figures = month_figures(self.group, DECEMBER, TODAY)
        self.assertEqual(
            ["Charlie", "Alpha", "Bravo"],
            [r["name"] for r in top_lists(figures["pilots"])["mined"]],
        )

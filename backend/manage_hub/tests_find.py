"""Admin's "Find a setting"."""

from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from buyback.models import EveBuybackSettings
from campaigns.tests.helpers import make_campaign
from eveonline.models import EveLocation
from eveuniverse.models import EveCategory, EveGroup, EveType
from freight.models import EveFreightRoute
from industry.models import IndustryLoyaltyPoint
from manage_hub.find import FIELDS, ROWS
from manage_hub.screens import SCREENS
from manage_hub.tests import ManageApiTestCase
from srp.models import (
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from taskboard.models import TaskRuleSetting
from taskboard.rules import RULES


class FindSettingsTestCase(ManageApiTestCase):
    def find(self, query, user=None):
        return self.get(f"/settings?q={query}", user or self.root).json()

    def place(self, number, name):
        return EveLocation.objects.create(
            location_id=number,
            location_name=f"{name} IV - Trade Hub",
            solar_system_id=number,
            solar_system_name=name,
            short_name=name,
        )

    def route(self, start, end, **fields):
        return EveFreightRoute.objects.create(
            origin_location=start, destination_location=end, **fields
        )

    def test_a_setting_is_found_by_part_of_its_name(self):
        settings = EveBuybackSettings.load()
        settings.demand_jita_buy = 0.8
        settings.save()
        [row] = self.find("demand")
        self.assertEqual(
            {
                "screen": "buyback",
                "section": "",
                "label": "In demand, share of Jita buy",
                "value": 80,
                "unit": "%",
            },
            row,
        )

    def test_buyback_stations_are_found_by_place(self):
        settings = EveBuybackSettings.load()
        settings.extra_locations.set([self.place(1, "Rens")])
        [row] = self.find("rens")
        self.assertEqual("Further stations", row["label"])
        self.assertEqual("Rens IV - Trade Hub", row["value"])

    def test_a_place_finds_its_routes_and_what_mentions_it(self):
        jita, rens = self.place(1, "Jita"), self.place(2, "Rens")
        hek = self.place(3, "Hek")
        self.route(jita, rens, isk_per_m3=300)
        self.route(rens, jita, isk_per_m3=350, active=False)
        self.route(rens, hek, isk_per_m3=100)
        found = self.find("jita")
        self.assertEqual(
            [
                ("Jita → Rens", 300, "ISK per m³"),
                ("Rens → Jita", "Off", ""),
                ("In demand, share of Jita buy", 100, "%"),
                ("Surplus, share of Jita buy", 90, "%"),
            ],
            [
                (
                    row["label"],
                    row["value"],
                    row["unit"],
                )
                for row in found
            ],
        )
        self.assertEqual("routes", found[0]["section"])

    def test_words_can_name_the_area_and_the_setting(self):
        self.route(self.place(1, "Jita"), self.place(2, "Rens"))
        self.assertEqual(
            ["Jita → Rens"],
            [row["label"] for row in self.find("freight rens")],
        )
        # Only the area: its lists, not every setting on them.
        self.assertEqual(
            ["Jump Freighters level", "Freight routes", "Freight kickouts"],
            [row["label"] for row in self.find("freight")],
        )
        self.assertEqual([], self.find("buyback rens"))

    def test_srp_shows_what_a_ship_pays_now(self):
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        group = EveGroup.objects.create(
            id=832, name="Logistics", eve_category=category, published=True
        )
        for number in range(3):
            program = ShipReimbursementProgram.objects.create(
                eve_type=EveType.objects.create(
                    id=11987 + number,
                    name=f"Guardian {number}",
                    eve_group=group,
                    published=True,
                )
            )
            for amount in (200, 220 + number):
                ShipReimbursementProgramAmount.objects.create(
                    program=program, srp_value=amount
                )
        self.find("guardian")  # The settings rows are made on first use.
        with self.assertNumQueries(self.queries_for("guardian 0")):
            found = self.find("guardian")
        self.assertEqual([220, 221, 222], [row["value"] for row in found])

    def queries_for(self, query):
        with CaptureQueriesContext(connection) as captured:
            self.find(query)
        return len(captured)

    def test_a_setting_is_found_by_its_value(self):
        settings = EveBuybackSettings.load()
        settings.demand_jita_buy = 0.83
        settings.location = self.place(1, "Amamake")
        settings.save()
        self.route(
            self.place(2, "Jita"), self.place(3, "Rens"), isk_per_m3=437
        )
        for query, label in (
            ("83%25", "In demand, share of Jita buy"),
            ("437", "Jita → Rens"),
            ("buyback amamake", "Main station"),
        ):
            with self.subTest(query):
                self.assertEqual(
                    [label], [row["label"] for row in self.find(query)]
                )

    def test_an_automatic_task_is_found_by_its_name_before_anyone_saved_it(
        self,
    ):
        rule = next(iter(RULES.values()))
        self.assertFalse(TaskRuleSetting.objects.exists())
        self.assertIn(
            ("task_rules", rule.label, True),
            [
                (row["screen"], row["label"], row["value"])
                for row in self.find(rule.label)
            ],
        )

    def test_a_delivery_location_the_manager_cannot_see_is_not_found(self):
        for number, audience in (
            (1, EveLocation.AUDIENCE_PUBLIC),
            (2, EveLocation.AUDIENCE_GROUPS),
        ):
            place = self.place(number, f"Keepstar {number}")
            place.industry_delivery = True
            place.audience = audience
            place.save()
        manager = self.grant(self.user, "industry.change_industryorder")
        self.assertEqual(
            ["Keepstar 1 IV - Trade Hub"],
            [row["label"] for row in self.find("keepstar", manager)],
        )
        self.assertEqual(2, len(self.find("keepstar")))

    def test_a_lists_own_name_finds_the_list(self):
        for query, label, screen in (
            ("kickouts", "Freight kickouts", "freight_routes"),
            ("delivery locations", "Delivery locations", "industry_settings"),
            ("product strategy", "Product strategy", "industry_settings"),
            ("keep in stock", "Keep in stock", "market_hubs"),
            ("automatic tasks", "Automatic tasks", "task_rules"),
        ):
            with self.subTest(query):
                self.assertEqual(
                    [(label, screen)],
                    [
                        (row["label"], row["screen"])
                        for row in self.find(query)
                    ],
                )

    def test_a_number_finds_only_the_rows_that_show_it(self):
        jita, rens = self.place(1, "Jita"), self.place(2, "Rens")
        hek = self.place(3, "Hek")
        self.route(jita, rens, isk_per_m3=300)
        self.route(rens, hek, isk_per_m3=300, active=False)
        self.route(
            jita,
            hek,
            isk_per_m3=300,
            route_type=EveFreightRoute.RouteType.FIXED,
            fixed_fee_millions=2.5,
        )

        def labels(query):
            return [row["label"] for row in self.find(query)]

        self.assertEqual(["Jita → Rens"], labels("300"))
        self.assertEqual(["Jita → Hek"], labels("2.5m"))
        self.assertEqual([], labels("300.5"))

    def test_a_decimal_does_not_match_a_whole_number(self):
        currency = IndustryLoyaltyPoint.objects.first()
        currency.default_isk_per_lp = 777
        currency.save()
        self.assertEqual(1, len(self.find("777")))
        self.assertEqual([], self.find("777.5"))

    def test_lp_prices_are_for_who_may_save_them(self):
        name = IndustryLoyaltyPoint.objects.first().name
        self.user.is_staff = True
        self.user.save()
        self.assertEqual([], self.find(name, self.user))
        self.assertNotEqual([], self.find(name))

    def test_an_undisclosed_campaign_is_not_found_by_who_cannot_see_it(self):
        manager = self.grant(self.user, "campaigns.change_campaign")
        make_campaign(name="Quiet Storm", undisclosed=True)
        with patch(
            "groups.helpers.feature_access.can_use_feature", return_value=False
        ):
            self.assertEqual([], self.find("quiet storm", manager))
        self.assertEqual(1, len(self.find("quiet storm")))

    def test_only_screens_the_person_can_open_are_searched(self):
        self.route(self.place(1, "Jita"), self.place(2, "Rens"))
        pilot = User.objects.create_user("pilot")
        self.assertEqual([], self.find("jita", pilot))
        self.assertEqual(
            401, self.client.get("/api/manage/settings?q=jita").status_code
        )

    def test_one_letter_and_strange_text_find_nothing(self):
        self.assertEqual([], self.find("j"))
        self.assertEqual([], self.find("%25%25"))

    def test_every_line_names_a_screen_and_real_fields(self):
        screens = {screen.key for screen in SCREENS}
        for field in FIELDS:
            self.assertIn(field.screen, screens)
            apps.get_model(field.model)._meta.get_field(field.name)
        for kind in ROWS:
            with self.subTest(kind.area, model=kind.model):
                self.assertIn(kind.screen, screens)
                rows = apps.get_model(kind.model).objects.order_by(*kind.order)
                for lookup in kind.lookups:
                    rows = rows.filter(**{f"{lookup}__icontains": "x"})
                if kind.related:
                    rows = rows.select_related(*kind.related)
                self.assertEqual([], list(rows))

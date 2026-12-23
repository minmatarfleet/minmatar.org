"""Freight checkout: competitor prices, alliance logistics on standard
routes, standard route suggestions and the settings page's tools."""

from datetime import timedelta

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveConstellation,
    EveGroup,
    EveRegion,
    EveSolarSystem,
    EveStation,
    EveType,
)

from app.testing import auth_headers
from eveonline.models import EveCorporation
from freight.helpers.freeform import (
    bank_systems,
    blackfrog_estimate,
    full_load_cost,
    quote,
    resolve_options,
)
from freight.models import (
    FREIGHT_CONTRACT_TYPE,
    FREIGHT_CORPORATION_ID,
    EveFreightRoute,
    FreightBlockedStationType,
    FreightContract,
    FreightServiceCorporation,
    FreightSystem,
)
from freight.tests_freeform import (
    AMAMAKE,
    ASSAH,
    B,
    FULL,
    HUOLA,
    JITA,
    JITA_44,
    M,
    RATTINI,
    FreeformBase,
    _corp_pilot,
    _location,
)


class BlackFrogTests(FreeformBase):
    def systems(self, a, b):
        bank = bank_systems()
        return bank[a], bank[b]

    def test_one_and_two_jumps_by_collateral_tier(self):
        one = self.systems(HUOLA, ASSAH)  # 8.1 LY
        two = self.systems(JITA, AMAMAKE)  # 14.4 LY straight
        for systems, collateral, expected in (
            (one, 0, 250),
            (one, 1 * B, 250),
            (one, 3 * B, 325),
            (one, 10 * B, 450),
            (two, 3 * B, 450),
            (two, 8 * B, 575),
        ):
            with self.subTest(collateral=collateral):
                self.assertEqual(
                    blackfrog_estimate(*systems, 1, collateral, self.settings),
                    expected * M,
                )

    def test_no_quote_outside_their_service(self):
        one = self.systems(HUOLA, ASSAH)
        self.assertIsNone(blackfrog_estimate(*one, 1, 11 * B, self.settings))
        self.assertIsNone(blackfrog_estimate(*one, 340_001, 0, self.settings))

    def test_quote_carries_comparisons(self):
        result = quote(
            self.huola.location_id, self.assah.location_id, FULL, 0, None
        )
        self.assertEqual(result.blackfrog_estimate, None)  # over 340k m³
        small = quote(
            self.huola.location_id, self.assah.location_id, 1_000, 0, None
        )
        self.assertEqual(small.blackfrog_estimate, 250 * M)
        self.assertTrue(small.show_savings)
        self.assertGreater(small.isotope_price, 0)
        self.assertGreater(small.return_ly, 0)

    def test_pushx_prices_are_settings(self):
        base = quote(
            self.huola.location_id, self.assah.location_id, 1, 0, None
        )
        self.settings.pushx_base_millions = 300
        self.settings.save()
        raised = quote(
            self.huola.location_id, self.assah.location_id, 1, 0, None
        )
        self.assertEqual(raised.pushx_estimate, base.pushx_estimate + 100 * M)


class AllianceLogisticsRouteTests(FreeformBase):
    def setUp(self):
        super().setUp()
        FreightServiceCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini Tribe", ticker="RAT"
        )
        self.ceo = _corp_pilot("ceo", RATTINI)
        self.route = EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amamake,
            isk_per_m3=150,
            alliance_isk_per_m3=50,
            collateral_modifier=0.01,
        )

    def test_alliance_price_on_a_standard_route(self):
        result = quote(
            JITA_44,
            self.amamake.location_id,
            10_000,
            2 * B,
            self.ceo,
            resolve_options(self.ceo, corporation_id=RATTINI),
        )
        self.assertEqual(result.kind, "core")
        self.assertEqual(result.service, "corporation")
        # 10,000 m³ × 50, and no collateral fee under 5B.
        self.assertEqual(result.reward, 500_000)

    def test_standard_pilots_pay_the_standard_price(self):
        result = quote(JITA_44, self.amamake.location_id, 10_000, 0, None)
        self.assertEqual(result.reward, 1_500_000)


class StandardRoutesApiTests(FreeformBase):
    def setUp(self):
        super().setUp()
        for origin, destination, price in (
            (self.jita, self.amamake, 400),
            (self.jita, self.huola, 450),
            (self.amamake, self.huola, 150),
            (self.amamake, self.assah, 160),
        ):
            EveFreightRoute.objects.create(
                origin_location=origin,
                destination_location=destination,
                isk_per_m3=price,
            )

    def test_routes_from_the_origin_then_into_the_destination(self):
        rows = (
            Client()
            .get(
                "/api/freight/standard-routes",
                {"origin_system_id": JITA, "destination_system_id": HUOLA},
            )
            .json()
        )
        self.assertEqual(
            [(r["group"], r["isk_per_m3"]) for r in rows],
            [("from", 400), ("from", 450), ("into", 150)],
        )
        self.assertEqual(rows[0]["origin"]["solar_system_name"], "Jita")


class PopularRoutesApiTests(FreeformBase):
    """The calculator's Popular routes: what pilots really ship."""

    def setUp(self):
        super().setUp()
        self.corporation = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID,
            name="Freight Corp",
            ticker="FRT",
        )
        self.next_id = 1

    def ship(self, start, end, count=1, *, days_ago=1, status="finished"):
        for _ in range(count):
            FreightContract.objects.create(
                contract_id=self.next_id,
                corporation=self.corporation,
                type=FREIGHT_CONTRACT_TYPE,
                assignee_id=FREIGHT_CORPORATION_ID,
                issuer_id=1,
                status=status,
                start_location_id=getattr(start, "location_id", start),
                end_location_id=getattr(end, "location_id", end),
                date_issued=timezone.now() - timedelta(days=days_ago + 1),
                date_completed=timezone.now() - timedelta(days=days_ago),
            )
            self.next_id += 1

    def routes(self, user=None):
        headers = auth_headers(user) if user else {}
        response = Client().get("/api/freight/popular-routes", **headers)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def lanes(self, user=None):
        return [
            (
                route["origin"]["solar_system_name"],
                route["destination"]["solar_system_name"],
            )
            for route in self.routes(user)
        ]

    def test_busiest_first_with_both_ends_filled_in(self):
        self.ship(self.amamake, self.jita, 2)
        self.ship(self.jita, self.amamake, 3)
        self.ship(self.huola, self.amamake, 1)
        self.assertEqual(
            self.lanes(),
            [("Jita", "Amamake"), ("Amamake", "Jita"), ("Huola", "Amamake")],
        )
        self.assertEqual(
            self.routes()[0],
            {
                "origin": {
                    "location_id": JITA_44,
                    "name": self.jita.location_name,
                    "solar_system_id": JITA,
                    "solar_system_name": "Jita",
                },
                "destination": {
                    "location_id": self.amamake.location_id,
                    "name": self.amamake.location_name,
                    "solar_system_id": AMAMAKE,
                    "solar_system_name": "Amamake",
                },
            },
        )

    def test_at_most_four(self):
        ends = [self.jita, self.amamake, self.huola]
        for start in ends:
            for end in ends:
                if start is not end:
                    self.ship(start, end)
        self.assertEqual(len(self.routes()), 4)

    def test_only_contracts_finished_in_the_last_90_days(self):
        self.ship(self.jita, self.amamake, days_ago=91)
        self.ship(self.amamake, self.jita, status="outstanding")
        self.assertEqual(self.routes(), [])
        self.ship(self.jita, self.huola, days_ago=89)
        self.assertEqual(self.lanes(), [("Jita", "Huola")])

    def test_two_stations_of_a_system_are_one_route(self):
        other = _location(1035000000999, AMAMAKE, "Amamake - Other")
        other.freight_active = True
        other.save()
        self.ship(self.jita, self.huola, 4)
        self.ship(self.jita, self.amamake, 3)
        self.ship(self.jita, other, 2)
        # Five to Amamake in all, between its busiest stations.
        self.assertEqual(
            self.lanes(), [("Jita", "Amamake"), ("Jita", "Huola")]
        )
        self.assertEqual(
            self.routes()[0]["destination"]["location_id"],
            self.amamake.location_id,
        )
        self.ship(other, self.amamake, 9)
        self.assertNotIn(("Amamake", "Amamake"), self.lanes())

    def test_only_ends_the_calculator_can_quote(self):
        self.ship(self.jita, self.amamake)
        self.ship(self.jita, self.huola, 2)
        self.ship(self.jita, 1099999999999, 5)
        self.huola.freight_active = False
        self.huola.save()
        self.assertEqual(self.lanes(), [("Jita", "Amamake")])
        FreightSystem.objects.filter(solar_system_id=JITA).update(active=False)
        self.assertEqual(self.routes(), [])

    def test_blocked_station_types_are_left_out(self):
        region = EveRegion.objects.create(id=10000030, name="Heimatar")
        constellation = EveConstellation.objects.create(
            id=20000334,
            name="Anher",
            eve_region=region,
            position_x=0,
            position_y=0,
            position_z=0,
        )
        system = EveSolarSystem.objects.create(
            id=AMAMAKE,
            name="Amamake",
            eve_constellation=constellation,
            security_status=0.4,
            position_x=0,
            position_y=0,
            position_z=0,
            enabled_sections=0,
        )
        category = EveCategory.objects.create(
            id=3, name="Station", published=True
        )
        group = EveGroup.objects.create(
            id=15, name="Station", eve_category=category, published=True
        )
        station_type = EveType.objects.create(
            id=1932, name="Minmatar Station", eve_group=group, published=True
        )
        FreightBlockedStationType.objects.filter(
            name="Minmatar Station"
        ).update(type_id=station_type.id)
        station = EveStation.objects.create(
            id=60005686,
            name="Amamake VI - Brutor Tribe Treasury",
            eve_solar_system=system,
            eve_type=station_type,
            max_dockable_ship_volume=1,
            office_rental_cost=0,
            reprocessing_efficiency=0.5,
            reprocessing_stations_take=0.05,
            position_x=0,
            position_y=0,
            position_z=0,
        )
        treasury = _location(
            station.id, AMAMAKE, station.name, structure=False
        )
        treasury.freight_active = True
        treasury.save()
        self.ship(self.jita, treasury, 5)
        self.assertEqual(self.routes(), [])

    def test_hidden_routes_are_left_out_for_everyone(self):
        EveFreightRoute.objects.create(
            origin_location=self.huola,
            destination_location=self.assah,
            shadow_contracts=True,
        )
        self.ship(self.huola, self.assah, 5)
        self.ship(self.jita, self.amamake)
        admin = User.objects.create(username="popular", is_superuser=True)
        for user in (None, admin):
            self.assertEqual(self.lanes(user), [("Jita", "Amamake")])

    def test_queries_do_not_grow_with_the_contracts(self):
        self.ship(self.jita, self.amamake)
        with CaptureQueriesContext(connection) as few:
            self.routes()
        self.ship(self.amamake, self.jita, 5)
        self.ship(self.huola, self.jita, 5)
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(len(self.routes()), 3)
        self.assertEqual(len(many), len(few))


class ManageCheckoutApiTests(FreeformBase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.chief = User.objects.create(username="freight_chief")
        self.chief.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="freight",
                codename="change_evefreightroute",
            )
        )

    def call(self, method, path, data=None, params=None):
        url = f"/api/freight/manage{path}"
        if params:
            return self.client.get(url, params, **auth_headers(self.chief))
        return getattr(self.client, method)(
            url,
            data=data,
            content_type="application/json",
            **auth_headers(self.chief),
        )

    def test_add_route_with_its_return(self):
        response = self.call(
            "post",
            "/routes",
            {
                "origin_location_id": self.amamake.location_id,
                "destination_location_id": self.assah.location_id,
                "isk_per_m3": 160,
                "alliance_isk_per_m3": 120,
                "add_return": True,
            },
        )
        self.assertEqual(response.status_code, 200)
        back = EveFreightRoute.objects.get(
            origin_location=self.assah, destination_location=self.amamake
        )
        self.assertEqual(
            (back.isk_per_m3, back.alliance_isk_per_m3), (160, 120)
        )
        # Adding it again does not duplicate the return.
        self.call(
            "post",
            "/routes",
            {
                "origin_location_id": self.amamake.location_id,
                "destination_location_id": self.assah.location_id,
                "add_return": True,
            },
        )
        self.assertEqual(
            EveFreightRoute.objects.filter(
                origin_location=self.assah, destination_location=self.amamake
            ).count(),
            1,
        )

    def test_route_list_has_freeform_full_load_and_systems(self):
        EveFreightRoute.objects.create(
            origin_location=self.huola,
            destination_location=self.assah,
            isk_per_m3=160,
        )
        row = self.call("get", "/routes").json()["routes"][0]
        self.assertEqual(
            row["freeform_full_load"], full_load_cost(HUOLA, ASSAH)
        )
        self.assertEqual(row["origin"]["solar_system_id"], HUOLA)
        self.assertIsNotNone(row["origin"]["security"])

    def test_pricing_preview_and_savings_settings(self):
        preview = self.call(
            "get",
            "/pricing/preview",
            params={
                "origin_system_id": HUOLA,
                "destination_system_id": ASSAH,
                "collateral": 0,
            },
        ).json()
        self.assertEqual(preview["cynos"], 1)
        self.assertEqual(
            preview["reward"],
            preview["fuel"]
            + preview["midpoints"]
            + preview["cargo"]
            + preview["collateral_fee"],
        )
        patched = self.call(
            "patch",
            "/pricing",
            {"show_savings": False, "blackfrog_2jump_4b_millions": 500},
        ).json()
        self.assertFalse(patched["show_savings"])
        self.assertEqual(patched["blackfrog_2jump_4b_millions"], 500)

    def test_blocked_station_counts(self):
        rows = self.call("get", "/blocked-station-types").json()
        self.assertIn("station_count", rows[0])

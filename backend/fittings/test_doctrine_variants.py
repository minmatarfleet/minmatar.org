"""Navy and Open: which ships each has, the switch, and the defaults
(docs/fittings.md, "Navy and Open")."""

from django.test import Client

from app.testing import auth_headers
from eveonline.models import EveLocation
from fittings.endpoints.doctrines.get_doctrine import make_doctrine_response
from fittings.fleet_role import FleetRole
from fittings.helpers.change_request_display import (
    format_doctrine_change_request_html,
)
from fittings.helpers.doctrine_variants import (
    default_variant,
    variant_for_fleet,
)
from fittings.helpers.history import doctrine_payload_from_revision
from fittings.models import (
    ChangeRevision,
    DOCTRINE_TYPE_NON_STRATEGIC,
    EveDoctrine,
    EveDoctrineChangeRequest,
    EveDoctrineFitting,
)
from fittings.tests_change_request_api import ChangeRequestApiBase
from fittings.variant_fixtures import make_typhoons, place

HOME = 1022167642188
AWAY = 60015176


def staging(pk, name, home=False):
    return EveLocation.objects.create(
        location_id=pk,
        location_name=f"{name} - Keepstar",
        short_name=name,
        solar_system_id=1,
        solar_system_name=name,
        staging_active=home,
        fleets_active=True,
    )


class VariantTestBase(ChangeRequestApiBase):
    def setUp(self):
        super().setUp()
        self.home = staging(HOME, "Amamake", home=True)
        self.away = staging(AWAY, "Assah")
        self.doctrine, self.fits = make_typhoons()
        self.doctrine.locations.set([self.home, self.away])

    def doctrine_json(self, doctrine=None):
        response = Client().get(
            f"/api/doctrines/{(doctrine or self.doctrine).pk}",
            **auth_headers(self.user),
        )
        self.assertEqual(200, response.status_code)
        return response.json()

    def ships_of(self, doctrine=None):
        """{hull: its variants}, from the doctrine endpoint."""
        body = self.doctrine_json(doctrine)
        return {
            row["name"].removeprefix("[FL33T] "): row["variants"]
            for key, rows in body.items()
            if key.endswith("_fittings")
            for row in rows
        }


class ShipsInEachVariantTests(VariantTestBase):
    def test_navy_has_what_the_gate_lets_in_and_open_tech_2_logi(self):
        both, navy, open_ = ["navy", "open"], ["navy"], ["open"]
        self.assertEqual(
            {
                "Typhoon": both,
                "Typhoon Fleet Issue": both,
                "Nestor": open_,
                "Augoror": navy,
                # The Academy's own logistics stay in both.
                "Exequror": both,
                "Guardian": open_,
                "Devoter": open_,
                # A tech 1 cruiser that isn't logistics.
                "Maller": both,
            },
            self.ships_of(),
        )

    def test_open_keeps_tech_1_logi_when_there_is_no_tech_2(self):
        EveDoctrineFitting.objects.filter(
            fitting=self.fits["Guardian"]
        ).delete()
        self.assertEqual(["navy", "open"], self.ships_of()["Augoror"])

    def test_tech_3_is_left_out_of_navy(self):
        place(self.doctrine, "Loki", "utility", FleetRole.FLEET_DISRUPTION)
        self.assertEqual(["open"], self.ships_of()["Loki"])

    def test_a_ship_the_universe_data_lacks_stays_in_open(self):
        self.fits["Maller"].ship_id = 999999
        self.fits["Maller"].save()
        self.assertEqual(["open"], self.ships_of()["Maller"])

    def test_without_a_navy_variant_no_ship_has_one(self):
        self.doctrine.navy_variant = False
        self.doctrine.save()
        self.assertEqual([], [v for v in self.ships_of().values() if v])
        body = self.doctrine_json()
        self.assertFalse(body["navy_variant"])
        self.assertIsNone(body["default_variant"])


class DefaultVariantTests(VariantTestBase):
    def test_a_new_doctrine_has_no_navy_variant(self):
        self.assertFalse(EveDoctrine.objects.get(name="Strat").navy_variant)

    def test_a_staging_nobody_chose_for_starts_on_open(self):
        for place_ in (self.home, self.away, None):
            self.assertEqual("open", default_variant(self.doctrine, place_))

    def test_the_page_opens_on_the_home_stagings_default(self):
        self.doctrine.default_variants = {str(HOME): "navy"}
        self.doctrine.save()
        body = self.doctrine_json()
        self.assertEqual("navy", body["default_variant"])

    def test_a_doctrine_at_no_staging_opens_on_open(self):
        self.doctrine.default_variants = {str(HOME): "navy"}
        self.doctrine.save()
        self.doctrine.locations.clear()
        body = self.doctrine_json()
        self.assertEqual("open", body["default_variant"])
        self.assertEqual([], body["staging_variants"])

    def test_the_editor_is_offered_navy_at_home_and_open_elsewhere(self):
        self.doctrine.navy_variant = False
        self.doctrine.save()
        response = make_doctrine_response(self.doctrine, self.superuser())
        self.assertEqual(
            [("Amamake", "navy"), ("Assah", "open")],
            [(row.name, row.variant) for row in response.staging_variants],
        )

    def superuser(self):
        self.user.is_superuser = True
        self.user.save()
        return self.user

    def test_a_fleet_takes_the_fcs_choice_over_the_default(self):
        self.doctrine.default_variants = {str(HOME): "navy"}
        self.assertEqual(
            "navy", variant_for_fleet(self.doctrine, self.home, None)
        )
        self.assertEqual(
            "open", variant_for_fleet(self.doctrine, self.home, "open")
        )

    def test_a_fleet_has_none_without_a_navy_variant(self):
        self.doctrine.navy_variant = False
        self.assertEqual(
            "", variant_for_fleet(self.doctrine, self.home, "navy")
        )
        self.assertEqual("", variant_for_fleet(None, self.home, "navy"))


class ChangingTheVariantTests(VariantTestBase):
    """It goes through the same review and history as any other change."""

    def setUp(self):
        super().setUp()
        self.doctrine.navy_variant = False
        self.doctrine.save()
        self._grant("change_doctrine_non_strategic")

    def propose(self, **overrides):
        composition = {
            role: list(
                EveDoctrineFitting.objects.filter(
                    doctrine=self.doctrine, role=role
                ).values_list("fitting_id", flat=True)
            )
            for role in ("primary", "secondary", "support", "utility")
        }
        response = self._post(
            f"doctrines/{self.doctrine.pk}/change-requests",
            {
                "name": "Typhoons",
                "type": DOCTRINE_TYPE_NON_STRATEGIC,
                "description": "",
                "composition": composition,
                "preview": False,
                **overrides,
            },
        )
        return response

    def turn_on(self, **defaults):
        response = self.propose(
            navy_variant=True,
            default_variants=defaults or {str(HOME): "navy"},
        )
        self.assertEqual(200, response.status_code, response.content)
        change = EveDoctrineChangeRequest.objects.latest("pk")
        return change, response.json()

    def approve(self, change):
        approver = self.superuser_named("approver")
        response = self._post(
            f"change-requests/doctrine/{change.pk}/review",
            {"action": "approve"},
            user=approver,
        )
        self.assertEqual(200, response.status_code, response.content)
        self.doctrine = EveDoctrine.objects.get(pk=self.doctrine.pk)

    def superuser_named(self, name):
        # pylint: disable-next=import-outside-toplevel
        from django.contrib.auth.models import User

        return User.objects.create_superuser(name)

    def test_turning_it_on_is_reviewed_and_says_what_changes(self):
        change, body = self.turn_on()
        self.assertFalse(
            EveDoctrine.objects.get(pk=self.doctrine.pk).navy_variant
        )
        rows = {row["field"]: row for row in body["request"]["diffs"]}
        self.assertEqual("Navy variant", rows["navy_variant"]["label"])
        self.assertIn(
            {"kind": "add", "text": "Amamake - Keepstar: Navy"},
            rows["default_variants"]["lines"],
        )
        self.assertIn(
            "Amamake: Navy",
            format_doctrine_change_request_html(change),
        )

        self.approve(change)
        self.assertTrue(self.doctrine.navy_variant)
        self.assertEqual({str(HOME): "navy"}, self.doctrine.default_variants)

    def test_a_staging_left_out_keeps_its_default(self):
        self.doctrine.navy_variant = True
        self.doctrine.default_variants = {str(AWAY): "navy"}
        self.doctrine.save()
        change, _ = self.turn_on(**{str(HOME): "navy"})
        self.approve(change)
        self.assertEqual(
            {str(HOME): "navy", str(AWAY): "navy"},
            self.doctrine.default_variants,
        )

    def test_a_place_it_is_not_flown_from_is_left_out(self):
        change, _ = self.turn_on(**{str(HOME): "navy", "42": "open"})
        self.assertEqual(
            {str(HOME): "navy"}, change.payload["default_variants"]
        )

    def test_an_unknown_variant_is_refused(self):
        response = self.propose(
            navy_variant=True, default_variants={str(HOME): "pirate"}
        )
        self.assertEqual(422, response.status_code, response.content)

    def test_an_edit_that_says_nothing_about_it_keeps_it(self):
        self.doctrine.navy_variant = True
        self.doctrine.default_variants = {str(HOME): "navy"}
        self.doctrine.save()
        self.assertEqual(200, self.propose(description="new").status_code)
        self.approve(EveDoctrineChangeRequest.objects.latest("pk"))
        self.assertEqual("new", self.doctrine.description)
        self.assertTrue(self.doctrine.navy_variant)
        self.assertEqual({str(HOME): "navy"}, self.doctrine.default_variants)

    def test_history_restores_the_version_before(self):
        change, _ = self.turn_on()
        self.approve(change)
        revisions = list(
            ChangeRevision.objects.filter(
                kind="doctrine", object_id=self.doctrine.pk
            ).order_by("pk")
        )
        before = doctrine_payload_from_revision(self.doctrine, revisions[-2])
        self.assertFalse(before["navy_variant"])
        after = doctrine_payload_from_revision(self.doctrine, revisions[-1])
        self.assertTrue(after["navy_variant"])
        self.assertEqual({str(HOME): "navy"}, after["default_variants"])


class ProposingADoctrineTests(ChangeRequestApiBase):
    def test_a_new_doctrine_can_ask_for_a_navy_variant(self):
        self._grant("change_doctrine_non_strategic")
        response = self._post(
            "doctrines/proposals",
            self._doctrine_body(
                name="Typhoons",
                type=DOCTRINE_TYPE_NON_STRATEGIC,
                navy_variant=True,
            ),
        )
        self.assertEqual(200, response.status_code, response.content)
        change = EveDoctrineChangeRequest.objects.get()
        self.assertTrue(change.payload["navy_variant"])

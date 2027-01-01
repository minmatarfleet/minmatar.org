"""Navy and Open: which ships each has, the switch, and the defaults
(docs/fittings.md, "Navy and Open")."""

from django.test import Client

from app.testing import auth_headers
from eveonline.models import EveLocation
from fittings.endpoints.doctrines.get_doctrine import make_doctrine_response
from fittings.helpers.change_request_display import (
    format_doctrine_change_request_html,
)
from fittings.helpers.doctrine_changes import apply_doctrine_payload
from fittings.helpers.doctrine_variants import (
    default_variant,
    hulls_through_navy_gate,
    variant_for_fleet,
)
from fittings.helpers.history import doctrine_payload_from_revision
from fittings.models import (
    ChangeRevision,
    DOCTRINE_TYPE_NON_STRATEGIC,
    EveDoctrine,
    EveDoctrineChangeRequest,
    EveDoctrineFitting,
    placements_of,
)
from fittings.tests_change_request_api import ChangeRequestApiBase
from fittings.variant_fixtures import (
    HULLS,
    make_hull,
    make_typhoons,
    place,
)
from market.helpers.qualification import get_doctrine_names_by_fitting_id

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
    def test_each_ship_says_the_variants_it_is_in(self):
        both, navy, open_ = ["navy", "open"], ["navy"], ["open"]
        self.assertEqual(
            {
                "Typhoon": both,
                "Typhoon Fleet Issue": both,
                "Nestor": open_,
                "Augoror": navy,
                "Exequror": both,
                "Guardian": open_,
                "Devoter": open_,
                "Maller": both,
            },
            self.ships_of(),
        )

    def test_a_navy_gate_refuses_tech_2_tech_3_pirate_and_unknown_hulls(self):
        ids = {name: HULLS[name][0] for name in HULLS}
        for name in HULLS:
            make_hull(name)
        allowed = hulls_through_navy_gate([*ids.values(), 999999])
        self.assertEqual(
            {
                "Typhoon",
                "Typhoon Fleet Issue",
                "Augoror",
                "Exequror",
                "Maller",
            },
            {name for name, pk in ids.items() if pk in allowed},
        )

    def test_the_list_of_fittings_says_which_hulls_pass_a_navy_gate(self):
        response = self.client.get("/api/fittings/")
        self.assertEqual(200, response.status_code)
        passes = {row["name"]: row["navy_gate"] for row in response.json()}
        self.assertIs(True, passes["[FL33T] Augoror"])
        self.assertIs(False, passes["[FL33T] Guardian"])
        self.assertIs(False, passes["[FL33T] Nestor"])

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


class ChangeTestBase(VariantTestBase):
    """A doctrine whose Navy variant is off, and editors to change it."""

    def setUp(self):
        super().setUp()
        EveDoctrineFitting.objects.filter(doctrine=self.doctrine).update(
            variant=""
        )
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

        return User.objects.filter(
            username=name
        ).first() or User.objects.create_superuser(name)


class ChangingTheVariantTests(ChangeTestBase):
    """It goes through the same review and history as any other change."""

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


class ShipsOfEachVariantTests(ChangeTestBase):
    """Each variant's own list: turning it on, editing one, turning it off."""

    def names(self, variant):
        """{list: the hulls in it}."""
        found = {}
        for role, name in (
            placements_of(self.doctrine, variant)
            .order_by("fitting__name")
            .values_list("role", "fitting__name")
        ):
            found.setdefault(role, []).append(name.removeprefix("[FL33T] "))
        return found

    def switched_on(self):
        change, body = self.turn_on()
        self.approve(change)
        return change, body

    def ids(self, **lists):
        return {
            role: [self.fits[name].pk for name in names]
            for role, names in lists.items()
        }

    def change(self, **overrides):
        response = self.propose(**overrides)
        self.assertEqual(200, response.status_code, response.content)
        self.approve(EveDoctrineChangeRequest.objects.latest("pk"))
        return response.json()

    def test_navy_starts_without_what_the_gate_refuses_and_open_keeps_all(
        self,
    ):
        before = self.names("open")
        _, body = self.switched_on()
        self.assertEqual(before, self.names("open"))
        self.assertEqual(
            {
                "primary": ["Typhoon", "Typhoon Fleet Issue"],
                "secondary": ["Exequror"],
                "support": ["Augoror"],
                "utility": ["Maller"],
            },
            self.names("navy"),
        )
        # The reviewer sees the ships it starts with.
        labels = [row["label"] for row in body["request"]["diffs"]]
        self.assertIn("Navy: Support", labels)

    def test_changing_the_navy_ships_leaves_open_alone(self):
        self.switched_on()
        before = self.names("open")
        self.change(
            composition=self.ids(**before),
            navy_composition=self.ids(
                primary=["Typhoon"], support=["Exequror", "Augoror"]
            ),
        )
        self.assertEqual(before, self.names("open"))
        self.assertEqual(
            {"primary": ["Typhoon"], "support": ["Augoror", "Exequror"]},
            self.names("navy"),
        )

    def test_changing_the_open_ships_leaves_navy_alone(self):
        self.switched_on()
        before = self.names("navy")
        # An app that doesn't know the Navy list sends none.
        self.change(composition=self.ids(primary=["Nestor"]))
        self.assertEqual({"primary": ["Nestor"]}, self.names("open"))
        self.assertEqual(before, self.names("navy"))

    def test_a_ship_has_its_own_role_in_each(self):
        self.switched_on()
        typhoon = str(self.fits["Typhoon"].pk)
        lists = self.names("navy")
        self.change(
            composition=self.ids(**self.names("open")),
            navy_composition=self.ids(**lists),
            navy_fleet_roles={typhoon: "fleet-support"},
        )
        roles = {
            variant: placements_of(self.doctrine, variant)
            .get(fitting=self.fits["Typhoon"])
            .fleet_role
            for variant in ("navy", "open")
        }
        self.assertEqual({"navy": "fleet-support", "open": "damage"}, roles)

    def test_turning_it_off_keeps_the_open_ships(self):
        self.switched_on()
        before = self.names("open")
        self.change(
            composition=self.ids(**before),
            navy_composition=self.ids(primary=["Maller"]),
        )
        body = self.change(composition=self.ids(**before), navy_variant=False)
        self.assertEqual(before, self.names("open"))
        self.assertEqual(
            {""},
            set(
                EveDoctrineFitting.objects.filter(
                    doctrine=self.doctrine
                ).values_list("variant", flat=True)
            ),
        )
        self.assertIn(
            "Navy: Core", [row["label"] for row in body["request"]["diffs"]]
        )

    def test_an_unknown_navy_fitting_is_refused(self):
        response = self.propose(
            navy_variant=True, navy_composition={"primary": [987654]}
        )
        self.assertEqual(400, response.status_code, response.content)

    def test_restoring_a_version_brings_its_navy_ships_back(self):
        self.switched_on()
        before = self.names("navy")
        version = ChangeRevision.objects.filter(
            kind="doctrine", object_id=self.doctrine.pk
        ).latest("number")
        self.change(
            composition=self.ids(**self.names("open")),
            navy_composition=self.ids(primary=["Maller"]),
        )
        payload = doctrine_payload_from_revision(self.doctrine, version)
        apply_doctrine_payload(self.doctrine, payload)
        self.assertEqual(before, self.names("navy"))


class BreakingTheVariantTests(ChangeTestBase):
    """Edges: who asks, empty and repeated changes, a doctrine that moved."""

    names = ShipsOfEachVariantTests.names
    switched_on = ShipsOfEachVariantTests.switched_on
    ids = ShipsOfEachVariantTests.ids
    change = ShipsOfEachVariantTests.change

    def submit(self, **overrides):
        self.switched_on()
        return self.change(
            composition=self.ids(**self.names("open")), **overrides
        )

    def review(self, change):
        return self._post(
            f"change-requests/doctrine/{change.pk}/review",
            {"action": "approve"},
            user=self.superuser_named("approver"),
        )

    def test_signed_out_and_without_the_right_change_nothing(self):
        url = f"/api/doctrines/{self.doctrine.pk}/change-requests"
        body = {**self._doctrine_body(), "navy_variant": True}
        response = Client().post(url, body, content_type="application/json")
        self.assertEqual(401, response.status_code)
        member = self.superuser_named("member")
        member.is_superuser = member.is_staff = False
        member.save()
        response = self._post(url.removeprefix("/api/"), body, user=member)
        self.assertEqual(403, response.status_code, response.content)
        self.assertEqual(0, EveDoctrineChangeRequest.objects.count())

    def test_an_emptied_navy_list_stays_empty(self):
        self.submit(navy_composition={})
        self.assertEqual({}, self.names("navy"))
        before = self.names("open")
        self.change(composition=self.ids(**before), description="x")
        self.assertEqual({}, self.names("navy"))
        self.assertEqual(before, self.names("open"))

    def test_asking_to_turn_it_on_again_does_not_recopy_navy(self):
        self.submit(navy_composition=self.ids(primary=["Maller"]))
        self.change(
            composition=self.ids(**self.names("open")),
            navy_variant=True,
            description="again",
        )
        self.assertEqual({"primary": ["Maller"]}, self.names("navy"))

    def test_the_same_change_twice_applies_once(self):
        change, _ = self.turn_on()
        again = self.propose(
            navy_variant=True, default_variants={str(HOME): "navy"}
        )
        self.assertEqual(409, again.status_code, again.content)
        self.assertEqual(200, self.review(change).status_code)
        rows = EveDoctrineFitting.objects.filter(doctrine=self.doctrine)
        count = rows.count()
        self.assertNotEqual(200, self.review(change).status_code)
        self.assertEqual(count, rows.count())

    def test_a_waiting_change_leaves_navy_ships_changed_since_alone(self):
        self.change(navy_variant=True)
        self.propose(
            description="Brawl", composition=self.ids(**self.names("open"))
        )
        waiting = EveDoctrineChangeRequest.objects.latest("pk")
        EveDoctrineFitting.objects.filter(
            doctrine=self.doctrine, fitting__name="[FL33T] Maller"
        ).update(variant="open")
        self.approve(waiting)
        self.assertNotIn("utility", self.names("navy"))
        self.assertIn("Maller", self.names("open")["utility"])

    def test_a_change_sent_while_it_was_off_does_not_turn_it_off(self):
        self.propose(description="Brawl", navy_variant=False)
        waiting = EveDoctrineChangeRequest.objects.latest("pk")
        EveDoctrine.objects.filter(pk=self.doctrine.pk).update(
            navy_variant=True
        )
        self.approve(waiting)
        self.doctrine.refresh_from_db()
        self.assertEqual("Brawl", self.doctrine.description)
        self.assertTrue(self.doctrine.navy_variant)

    def test_a_default_that_stays_is_not_in_the_diff(self):
        self.change(
            navy_variant=True,
            default_variants={str(HOME): "navy", str(AWAY): "navy"},
        )
        body = self.propose(
            composition=self.ids(**self.names("open")),
            default_variants={str(HOME): "navy", str(AWAY): "open"},
        ).json()
        row = next(
            row
            for row in body["request"]["diffs"]
            if row["field"] == "default_variants"
        )
        self.assertEqual(2, len(row["lines"]), row)

    def test_the_market_names_a_doctrine_once_for_a_fit_in_both(self):
        fit = self.fits["Typhoon"]
        place(self.doctrine, "Typhoon", "support", variant="navy")
        self.assertEqual(
            {fit.pk: ["Typhoons"]}, get_doctrine_names_by_fitting_id([fit.pk])
        )

    def test_a_retired_fit_does_not_block_turning_it_on(self):
        before = {**self.names("open"), "utility": ["Maller"]}
        self.fits["Devoter"].delete()
        self.change(composition=self.ids(**before), navy_variant=True)
        self.assertTrue(self.doctrine.navy_variant)
        self.assertNotIn("Devoter", self.ships_of())

    def test_turning_it_on_at_no_staging_keeps_no_default(self):
        self.doctrine.locations.clear()
        change, _ = self.turn_on(**{str(HOME): "navy"})
        self.approve(change)
        self.assertEqual({}, self.doctrine.default_variants)
        self.assertEqual("open", self.doctrine_json()["default_variant"])

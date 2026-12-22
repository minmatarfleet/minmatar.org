"""Which Fleet Roles guide a fit is under in a doctrine
(fittings/helpers/fleet_roles.py), and the reviewers' choice over it."""

import importlib
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test.utils import CaptureQueriesContext
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from fittings.helpers.change_request_api import doctrine_diffs
from fittings.helpers.doctrine_changes import (
    apply_doctrine_payload,
    doctrine_state_changed,
)
from fittings.helpers.fleet_roles import role_from_fit
from fittings.helpers.history import (
    change_history,
    doctrine_payload_from_revision,
)
from fittings.helpers.doctrine_specs import clean_capital_order
from fittings.helpers.proposals import doctrine_payload_from_instance
from fittings.models import (
    ChangeRevision,
    EveDoctrine,
    EveDoctrineFitting,
    EveFitting,
    RevisionSource,
    capital_order_for_doctrine,
    fleet_roles_for_doctrine,
)
from fittings.revisions import DOCTRINE, changing
from fittings.tests_change_request_api import ChangeRequestApiBase

roles_migration = importlib.import_module(
    "fittings.migrations.0050_doctrine_roles"
)
tackle_migration = importlib.import_module(
    "fittings.migrations.0053_tackle_is_support"
)
order_migration = importlib.import_module(
    "fittings.migrations.0052_capital_order"
)


def eft(*modules, cargo=(), name="Fit"):
    lines = [f"[Rifter, {name}]"]
    for module, count in modules:
        lines += [module] * count
    return "\r\n".join([*lines, "", *(f"{name} x4" for name in cargo)])


BURST = ("Armored Command Burst II", 3)
FIELD_GENERATOR = ("Micro Jump Field Generator", 1)
BUBBLE = ("Interdiction Sphere Launcher I, Warp Disrupt Probe", 1)
FOCUSED_BUBBLE = ("Warp Disruption Field Generator II", 1)
ECM = ("Morpheus Enduring Magnetometric ECM", 4)
ARMOR_REP = ("Large Remote Armor Repairer II", 4)
SHIELD_REP = ("Medium Remote Shield Booster II", 3)
CAP_TRANSFER = ("Medium Inductive Compact Remote Capacitor Transmitter", 3)
SPOOLING_REP = ("Perun Heavy Mutadaptive Remote Armor Repairer", 1)
NEUT = ("Heavy Gremlin Compact Energy Neutralizer", 3)
NOS = ("Small Knave Scoped Energy Nosferatu", 5)
SMARTBOMB = ("Federation Navy Large Plasma Smartbomb", 7)
GUN = ("Mega Pulse Laser II, Scorch L", 8)


class RoleFromFitTests(TestCase):
    def test_modules_give_the_role(self):
        for expected, placement, *modules in (
            ("damage", "primary", GUN),
            # An academy fit without a support module is a damage ship.
            ("damage", "secondary", GUN),
            ("fleet-support", "support", GUN),
            ("fleet-support", "utility", GUN),
            ("fleet-support", "support", BURST),
            # Bursts outrank the generator of a command destroyer.
            ("fleet-support", "support", BURST, FIELD_GENERATOR),
            ("fleet-disruption", "support", FIELD_GENERATOR),
            ("fleet-disruption", "utility", BUBBLE),
            ("fleet-support", "support", FOCUSED_BUBBLE),
            ("electronic-warfare", "secondary", ECM),
            ("remote-repair", "primary", ARMOR_REP),
            ("remote-repair", "support", SHIELD_REP),
            ("remote-repair", "support", CAP_TRANSFER),
            ("remote-repair", "primary", SPOOLING_REP, GUN),
            ("capacitor-warfare", "secondary", NEUT),
            # Nosferatus keep a tackler running; they don't drain a fleet.
            ("fleet-support", "support", NOS),
            # A smartbomb battleship is the damage where it is the main ship.
            ("damage", "primary", SMARTBOMB),
            ("fleet-disruption", "support", SMARTBOMB),
        ):
            with self.subTest(placement=placement, modules=modules):
                self.assertEqual(
                    expected, role_from_fit(eft(*modules), placement)
                )

    def test_too_few_modules_do_not_make_the_role(self):
        for module in (
            ("Armored Command Burst II", 1),
            ("Large Remote Armor Repairer II", 1),
            ("Heavy Gremlin Compact Energy Neutralizer", 2),
            ("Federation Navy Large Plasma Smartbomb", 3),
            # A rig, not a repairer.
            ("Large Remote Repair Augmentor I", 2),
        ):
            with self.subTest(module=module):
                self.assertEqual(
                    "damage", role_from_fit(eft(GUN, module), "primary")
                )

    def test_cargo_does_not_count(self):
        fit = eft(
            GUN,
            cargo=["Languid Enduring Ladar ECM", "Armored Command Burst I"],
        )
        self.assertEqual("damage", role_from_fit(fit, "primary"))

    def test_capitals_and_alts_have_no_role(self):
        for placement in ("capitals", "alts"):
            self.assertIsNone(role_from_fit(eft(ARMOR_REP), placement))

    def test_an_empty_fit_still_has_one(self):
        self.assertEqual("damage", role_from_fit("", "primary"))


class DoctrineRoleTests(ChangeRequestApiBase):
    def setUp(self):
        super().setUp()
        self.placement = self.strategic.evedoctrinefitting_set.get()

    def _doctrine(self):
        return self.client.get(f"/api/doctrines/{self.strategic.id}").json()

    def _change(self, **body):
        body.setdefault(
            "composition", {"primary": [self.fitting.id], "secondary": []}
        )
        return self._post(
            f"doctrines/{self.strategic.id}/change-requests",
            self._doctrine_body(**body),
        )

    def test_the_api_says_what_each_fit_does(self):
        logi = EveFitting.objects.create(
            name="Logi",
            eft_format=eft(ARMOR_REP, name="Logi"),
            ship_id=1,
            description="",
        )
        carrier = EveFitting.objects.create(
            name="Carrier",
            eft_format=eft(name="Carrier"),
            ship_id=2,
            description="",
        )
        for fitting, role in ((logi, "primary"), (carrier, "capitals")):
            EveDoctrineFitting.objects.create(
                doctrine=self.strategic, fitting=fitting, role=role
            )
        one = self._doctrine()
        listed = self.client.get("/api/doctrines/").json()
        for doctrine in (one, listed[0]):
            main, healer = doctrine["primary_fittings"]
            self.assertEqual("damage", main["doctrine_role"])
            self.assertTrue(main["main_ship"])
            self.assertFalse(main["doctrine_role_set"])
            # Logistics is needed, but it isn't the doctrine's ship.
            self.assertEqual("remote-repair", healer["doctrine_role"])
            self.assertFalse(healer["main_ship"])
            capital = doctrine["capitals_fittings"][0]
            self.assertIsNone(capital["doctrine_role"])
            self.assertFalse(capital["main_ship"])

    def test_a_bigger_doctrine_costs_no_more_queries(self):
        def queries():
            with CaptureQueriesContext(connection) as context:
                response = self.client.get("/api/doctrines/")
            self.assertEqual(200, response.status_code)
            return len(context)

        self.fitting.set_tag_slugs(["nullsec"], write_history=False)
        before = queries()
        for number in range(3):
            fitting = EveFitting.objects.create(
                name=f"Extra {number}",
                eft_format=eft(GUN, name=f"Extra {number}"),
                ship_id=1,
                description="",
            )
            fitting.set_tag_slugs(["nullsec"], write_history=False)
            EveDoctrineFitting.objects.create(
                doctrine=self.strategic, fitting=fitting, role="support"
            )
        self.assertEqual(before, queries())

    def test_a_reviewers_choice_wins(self):
        self.placement.fleet_role = "capacitor-warfare"
        self.placement.save()
        fit = self._doctrine()["primary_fittings"][0]
        self.assertEqual("capacitor-warfare", fit["doctrine_role"])
        self.assertTrue(fit["doctrine_role_set"])
        self.assertFalse(fit["main_ship"])

    def test_an_edit_can_set_a_role_once_approved(self):
        self._grant("change_doctrine_strategic", "approve_doctrine_strategic")
        roles = {str(self.fitting.id): "fleet-support"}
        response = self._change(fleet_roles=roles)
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual(
            [["fleet role", "Rifter Fit: Fleet Support"]],
            [
                [diff["label"], diff["lines"][0]["text"]]
                for diff in response.json()["diffs"]
            ],
        )
        self.assertEqual({}, fleet_roles_for_doctrine(self.strategic))
        request = self.strategic.change_requests.get()
        self._post(
            f"change-requests/doctrine/{request.pk}/review",
            {"action": "approve"},
        )
        self.assertEqual(roles, fleet_roles_for_doctrine(self.strategic))

    def test_an_unknown_role_is_refused(self):
        self._grant("change_doctrine_strategic")
        response = self._change(fleet_roles={str(self.fitting.id): "boss"})
        self.assertEqual(422, response.status_code)

    def test_an_edit_that_leaves_roles_out_keeps_them(self):
        self.placement.fleet_role = "fleet-support"
        self.placement.save()
        self._grant("change_doctrine_strategic")
        response = self._change()
        self.assertEqual("Nothing changed.", response.json()["detail"])
        payload = doctrine_payload_from_instance(self.strategic)
        del payload["fleet_roles"]
        # Moved to another list, it is still the same ship.
        payload["composition"] = {"support": [self.fitting.id]}
        apply_doctrine_payload(self.strategic, payload)
        self.assertEqual(
            {str(self.fitting.id): "fleet-support"},
            fleet_roles_for_doctrine(self.strategic),
        )

    def test_a_role_goes_with_its_fit_and_can_be_cleared(self):
        self.placement.fleet_role = "fleet-support"
        self.placement.save()
        payload = doctrine_payload_from_instance(self.strategic)
        self.assertFalse(doctrine_state_changed(self.strategic, payload))
        # Not in the doctrine: nothing to set.
        payload["fleet_roles"][str(self.second.id)] = "damage"
        self.assertFalse(doctrine_state_changed(self.strategic, payload))
        payload["fleet_roles"] = {}
        self.assertTrue(doctrine_state_changed(self.strategic, payload))
        self.assertEqual(
            ["fleet_roles"],
            [d["field"] for d in doctrine_diffs(self.strategic, payload)],
        )
        apply_doctrine_payload(self.strategic, payload)
        self.assertEqual({}, fleet_roles_for_doctrine(self.strategic))

    def test_a_new_doctrine_can_come_with_roles(self):
        self.user.is_superuser = True
        self.user.save()
        response = self._post(
            "doctrines/admin",
            {
                "name": "New",
                "type": "non_strategic",
                "composition": {"support": [self.fitting.id]},
                "fleet_roles": {str(self.fitting.id): "damage"},
            },
        )
        self.assertEqual(200, response.status_code, response.content)
        fit = response.json()["support_fittings"][0]
        self.assertEqual("damage", fit["doctrine_role"])

    def test_the_history_keeps_and_restores_roles(self):
        payload = doctrine_payload_from_instance(self.strategic)
        payload["fleet_roles"] = {str(self.fitting.id): "fleet-support"}
        apply_doctrine_payload(self.strategic, payload)
        newest, *_ = change_history(DOCTRINE, self.strategic.pk)
        self.assertEqual(
            [("fleet role", "Rifter Fit: Fleet Support")],
            [
                (change["label"], change["lines"][0]["text"])
                for change in newest["changes"]
            ],
        )
        versions = ChangeRevision.objects.filter(
            kind=DOCTRINE, object_id=self.strategic.pk
        ).order_by("-number")
        for version, expected in (
            (versions[0], payload["fleet_roles"]),
            (versions[1], {}),
        ):
            self.assertEqual(
                expected,
                doctrine_payload_from_revision(self.strategic, version)[
                    "fleet_roles"
                ],
            )


class CapitalOrderTests(ChangeRequestApiBase):
    def setUp(self):
        super().setUp()
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        hulls = (
            ("Navy Dread", "Dreadnought"),
            ("Dread", "Dreadnought"),
            ("Apostle", "Force Auxiliary"),
        )
        for number, (name, group) in enumerate(hulls, start=900):
            EveType.objects.create(
                id=number,
                name=name,
                published=True,
                eve_group=EveGroup.objects.get_or_create(
                    name=group,
                    defaults={
                        "id": number,
                        "published": True,
                        "eve_category": category,
                    },
                )[0],
            )
        self.navy, self.plain, self.fax = (
            EveFitting.objects.create(
                name=name,
                eft_format=eft(name=name),
                ship_id=number,
                description="",
            )
            for number, (name, _) in enumerate(hulls, start=900)
        )
        for fitting in (self.navy, self.plain):
            EveDoctrineFitting.objects.create(
                doctrine=self.strategic, fitting=fitting, role="capitals"
            )
        self.order = {
            str(self.navy.pk): "primary",
            str(self.plain.pk): "secondary",
        }

    def _payload(self, **changes):
        return {**doctrine_payload_from_instance(self.strategic), **changes}

    def _capitals(self):
        doctrine = self.client.get(
            f"/api/doctrines/{self.strategic.id}"
        ).json()
        return {
            fit["name"]: fit["capital_order"]
            for fit in doctrine["capitals_fittings"]
        }

    def _change(self, **body):
        return self._post(
            f"doctrines/{self.strategic.id}/change-requests",
            self._doctrine_body(
                composition={
                    "primary": [self.fitting.id],
                    "capitals": [self.navy.pk, self.plain.pk],
                },
                **body,
            ),
        )

    def test_an_edit_can_order_the_dreads_once_approved(self):
        self._grant("change_doctrine_strategic", "approve_doctrine_strategic")
        response = self._change(capital_order=self.order)
        self.assertEqual(200, response.status_code, response.content)
        (diff,) = response.json()["diffs"]
        self.assertEqual("capital order", diff["label"])
        self.assertEqual(
            ["Dread: Secondary", "Navy Dread: Primary"],
            [line["text"] for line in diff["lines"]],
        )
        self.assertEqual({"Navy Dread": None, "Dread": None}, self._capitals())
        request = self.strategic.change_requests.get()
        self._post(
            f"change-requests/doctrine/{request.pk}/review",
            {"action": "approve"},
        )
        self.assertEqual(
            {"Navy Dread": "primary", "Dread": "secondary"}, self._capitals()
        )

    def test_an_unknown_place_is_refused(self):
        self._grant("change_doctrine_strategic")
        response = self._change(capital_order={str(self.navy.pk): "third"})
        self.assertEqual(422, response.status_code)

    def test_each_class_has_one_primary(self):
        self._grant("change_doctrine_strategic")
        response = self._change(
            capital_order={key: "primary" for key in self.order}
        )
        self.assertEqual(400, response.status_code)
        self.assertEqual(
            "Dreads: only one can be primary.", response.json()["detail"]
        )
        both = {str(self.navy.pk): "primary", str(self.fax.pk): "primary"}
        composition = {role: [] for role, _ in EveDoctrineFitting.role_choices}
        composition["capitals"] = [self.navy.pk, self.fax.pk]
        self.assertEqual(both, clean_capital_order(both, composition))

    def test_the_api_gives_the_class(self):
        self.strategic.evedoctrinefitting_set.create(
            fitting=self.fax, role="capitals"
        )
        doctrine = self.client.get(
            f"/api/doctrines/{self.strategic.id}"
        ).json()
        self.assertEqual(
            {"Navy Dread": "dread", "Dread": "dread", "Apostle": "fax"},
            {
                fit["name"]: fit["capital_class"]
                for fit in doctrine["capitals_fittings"]
            },
        )
        self.assertIsNone(doctrine["primary_fittings"][0]["capital_class"])

    def test_an_edit_that_leaves_the_order_out_keeps_it(self):
        apply_doctrine_payload(
            self.strategic, self._payload(capital_order=self.order)
        )
        self._grant("change_doctrine_strategic")
        self.assertEqual("Nothing changed.", self._change().json()["detail"])
        payload = self._payload(name="Renamed")
        del payload["capital_order"]
        apply_doctrine_payload(self.strategic, payload)
        self.assertEqual(
            self.order, capital_order_for_doctrine(self.strategic)
        )

    def test_only_capitals_have_an_order(self):
        payload = self._payload(
            capital_order={str(self.fitting.pk): "primary"}
        )
        self.assertFalse(doctrine_state_changed(self.strategic, payload))
        apply_doctrine_payload(self.strategic, payload)
        self.assertEqual({}, capital_order_for_doctrine(self.strategic))
        # Moved out of the capitals, a dread loses its place.
        apply_doctrine_payload(
            self.strategic, self._payload(capital_order=self.order)
        )
        payload = self._payload()
        payload["composition"]["capitals"].remove(self.navy.pk)
        payload["composition"]["support"] = [self.navy.pk]
        apply_doctrine_payload(self.strategic, payload)
        self.assertEqual(
            {str(self.plain.pk): "secondary"},
            capital_order_for_doctrine(self.strategic),
        )

    def test_a_new_doctrine_can_come_with_an_order(self):
        self.user.is_superuser = True
        self.user.save()
        response = self._post(
            "doctrines/admin",
            {
                "name": "New",
                "type": "non_strategic",
                "composition": {"capitals": [self.navy.pk]},
                "capital_order": {str(self.navy.pk): "primary"},
            },
        )
        self.assertEqual(200, response.status_code, response.content)
        fit = response.json()["capitals_fittings"][0]
        self.assertEqual("primary", fit["capital_order"])

    def test_the_history_keeps_and_restores_the_order(self):
        with changing(self.user, RevisionSource.REQUEST):
            apply_doctrine_payload(
                self.strategic, self._payload(capital_order=self.order)
            )
        newest, *_ = change_history(DOCTRINE, self.strategic.pk)
        self.assertEqual(
            ["capital order"],
            [change["label"] for change in newest["changes"]],
        )
        versions = ChangeRevision.objects.filter(
            kind=DOCTRINE, object_id=self.strategic.pk
        ).order_by("-number")
        for version, expected in (
            (versions[0], self.order),
            (versions[1], {}),
        ):
            self.assertEqual(
                expected,
                doctrine_payload_from_revision(self.strategic, version)[
                    "capital_order"
                ],
            )


class RolesMigrationTests(TestCase):
    def _run(self):
        roles_migration.set_roles(apps, SimpleNamespace(connection=connection))

    def _place(self, doctrine, fitting, role):
        doctrine, _ = EveDoctrine.objects.get_or_create(
            name=doctrine, defaults={"type": "strategic", "description": ""}
        )
        fitting, _ = EveFitting.objects.get_or_create(
            name=fitting,
            defaults={"eft_format": "", "ship_id": 1, "description": ""},
        )
        return EveDoctrineFitting.objects.create(
            doctrine=doctrine, fitting=fitting, role=role
        )

    def test_it_sets_the_agreed_roles_and_keeps_a_reviewers(self):
        dominix = self._place(
            "Cruisefields", "[FL33T] Pointrunner Dominix", "support"
        )
        harbinger = self._place(
            "Plexing", "[NVY] Beam Harbinger Navy Issue", "support"
        )
        EveDoctrineFitting.objects.filter(pk=harbinger.pk).update(
            fleet_role="fleet-support"
        )
        elsewhere = self._place(
            "Other", "[FL33T] Pointrunner Dominix", "support"
        )
        self._run()
        self._run()
        for row in (dominix, harbinger, elsewhere):
            row.refresh_from_db()
        self.assertEqual("damage", dominix.fleet_role)
        self.assertEqual("fleet-support", harbinger.fleet_role)
        self.assertEqual("", elsewhere.fleet_role)

    def test_it_orders_the_capitals_and_keeps_a_reviewers(self):
        navy_name, plain_name, archon_name, _ = (
            name for name, _ in order_migration.ORDER
        )
        navy = self._place("TFIs", navy_name, "capitals")
        plain = self._place("TFIs", plain_name, "capitals")
        chosen = self._place("Napocs", navy_name, "capitals")
        EveDoctrineFitting.objects.filter(pk=chosen.pk).update(
            capital_order="secondary"
        )
        archon = self._place("Napocs", archon_name, "capitals")
        # Not one of the two doctrines this was decided for.
        only = self._place("Typhoons", plain_name, "capitals")
        for _ in range(2):
            order_migration.set_order(
                apps, SimpleNamespace(connection=connection)
            )
        for row, expected in (
            (navy, "primary"),
            (plain, "secondary"),
            (archon, "primary"),
            (chosen, "secondary"),
            (only, ""),
        ):
            row.refresh_from_db()
            self.assertEqual(expected, row.capital_order)

    def test_it_moves_tackle_to_support_once(self):
        moved = self._place("Assfrigs", "[FL33T] Tackle Punisher", "secondary")
        elsewhere = self._place(
            "Other", "[FL33T] Tackle Punisher", "secondary"
        )
        for role in ("secondary", "support"):
            self._place("Torpfields", "[FL33T] Tackle Maller", role)
        for _ in range(2):
            tackle_migration.move_tackle(
                apps, SimpleNamespace(connection=connection)
            )
        moved.refresh_from_db()
        elsewhere.refresh_from_db()
        self.assertEqual("support", moved.role)
        self.assertEqual("secondary", elsewhere.role)
        self.assertEqual(
            ["support"],
            list(
                EveDoctrineFitting.objects.filter(
                    doctrine__name="Torpfields"
                ).values_list("role", flat=True)
            ),
        )

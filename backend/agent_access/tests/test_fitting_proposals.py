"""Proposing fits and doctrines through the pilot MCP, end to end.

What a proposal must guarantee: nothing goes live, the fitting engine has
checked the fit, and only a person on the site can approve it.
"""

import json

from django.contrib.auth.models import User
from django.test import Client
from eveonline.models import EveLocation
from eveuniverse.models import EveCategory, EveGroup, EveType

from agent_access import fitting_tools
from app.testing import make_token
from capabilities.tests.helpers import (
    fixture_eft,
    fixture_sde,
    store_fixture_snapshot,
)
from fittings.eft import item_quantities, parse_eft_header
from fittings.helpers.history import change_history
from fittings.models import (
    DOCTRINE_TYPE_EXPERIMENTAL,
    DOCTRINE_TYPE_STRATEGIC,
    ChangeRequestSource,
    EveDoctrine,
    EveDoctrineChangeRequest,
    EveDoctrineFitting,
    EveFitting,
    EveFittingChangeRequest,
    EveFittingRefit,
)

from fittings.revisions import FITTING

from .pilot_helpers import PilotTestCase

EFT = fixture_eft("tackle_punisher").strip()
NAME = parse_eft_header(EFT)[1]


def seed_types(*names):
    """EveTypes for these items, copied from the engine's test data."""
    sde = fixture_sde()
    for name in names:
        type_id = sde.resolve(name)
        assert type_id, name
        group_id = sde.group_id(type_id)
        group_name, category_id = sde.groups[group_id]
        category, _ = EveCategory.objects.get_or_create(
            id=category_id,
            defaults={"name": f"Category {category_id}", "published": True},
        )
        group, _ = EveGroup.objects.get_or_create(
            id=group_id,
            defaults={
                "name": group_name,
                "published": True,
                "eve_category": category,
            },
        )
        EveType.objects.get_or_create(
            id=type_id,
            defaults={"name": name, "published": True, "eve_group": group},
        )


class FittingProposalsTest(PilotTestCase):
    @classmethod
    def setUpTestData(cls):  # pylint: disable=invalid-name
        super().setUpTestData()
        store_fixture_snapshot()
        seed_types(*item_quantities(EFT))

    def setUp(self):
        super().setUp()
        self.fitting = EveFitting.objects.create(
            name=NAME, eft_format=EFT, ship_id=597, description="old"
        )
        self.doctrine = EveDoctrine.objects.create(
            name="Strat", type=DOCTRINE_TYPE_STRATEGIC, description="d"
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=self.fitting, role="primary"
        )
        self.chief = self.member("chief")
        self.proposer = self.member("proposer")
        self.readiness_tribe(chief=self.chief, members=[self.proposer])
        self.token = self.sign_in(self.proposer)["access_token"]

    def tool(self, name, arguments=None, token=None):
        reply = self.call_tool(token or self.token, name, arguments).json()
        self.assertIn("result", reply, reply)
        return reply["result"]

    def filed(self, name, arguments):
        """The pending request a proposal filed."""
        result = self.tool(name, arguments)
        self.assertFalse(result["isError"], result)
        request = result["structuredContent"]["change_request"]
        self.assertEqual("pending", request["status"])
        self.assertEqual("assistant", request["submitted_via"])
        self.assertFalse(request["can_review"])
        return result["structuredContent"]

    def refused(self, name, arguments, because):
        result = self.tool(name, arguments)
        self.assertTrue(result["isError"], result)
        self.assertIn(because, result["content"][0]["text"])
        self.assertFalse(EveFittingChangeRequest.objects.exists())
        self.assertFalse(EveDoctrineChangeRequest.objects.exists())

    def site(self, user, method, path, body=None):
        return getattr(Client(), method)(
            f"/api/change-requests/{path}",
            json.dumps(body) if body is not None else None,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    # Fits ---------------------------------------------------------------

    def test_a_new_fit_waits_for_a_person(self):
        eft = EFT.replace(NAME, "New Punisher")
        filed = self.filed(
            "propose_fitting",
            {
                "eft_format": eft,
                "description": "guide",
                "tags": "nullsec, nanogang",
                "note": "why",
            },
        )
        self.assertTrue(filed["fit_check"]["fits"])
        self.assertIn("/ships/doctrines/review/", filed["review_url"])
        self.assertEqual("why", filed["change_request"]["submit_note"])
        self.assertFalse(
            EveFitting.objects.filter(name="New Punisher").exists()
        )
        row = EveFittingChangeRequest.objects.get()
        self.assertEqual(ChangeRequestSource.ASSISTANT, row.submitted_via)
        self.assertEqual(["nanogang", "nullsec"], row.payload["tags"])

    def test_an_edit_keeps_what_it_leaves_out(self):
        self.fitting.set_tag_slugs(["nullsec"])
        self.filed(
            "propose_fitting_change",
            {
                "fitting_id": self.fitting.pk,
                "name": "Renamed Punisher",
                "note": "why",
            },
        )
        payload = EveFittingChangeRequest.objects.get().payload
        self.assertEqual(
            EFT.replace(NAME, "Renamed Punisher").splitlines(),
            payload["eft_format"].splitlines(),
        )
        self.assertEqual("old", payload["description"])
        self.assertEqual(["nullsec"], payload["tags"])
        self.fitting.refresh_from_db()
        self.assertEqual(NAME, self.fitting.name)

    def test_unknown_items_are_refused(self):
        self.refused(
            "propose_fitting",
            {
                "eft_format": EFT.replace(NAME, "New") + "\nMade Up Module II",
                "note": "why",
            },
            "Unknown items: Made Up Module II",
        )

    def test_a_fit_that_does_not_fit_at_all_v_is_refused(self):
        seed_types("1600mm Steel Plates II")
        lines = EFT.replace(NAME, "New").splitlines()
        lines[2:2] = ["1600mm Steel Plates II"] * 2
        self.refused(
            "propose_fitting",
            {"eft_format": "\n".join(lines), "note": "why"},
            "doesn't fit even with every skill at V: ",
        )

    def test_a_fit_with_more_modules_than_places_is_refused(self):
        rig = "Small Trimark Armor Pump I"
        plate = "400mm Rolled Tungsten Compact Plates"
        for extra, because in (
            (rig, "too many rigs"),
            (plate, "too many low-slot modules"),
            ("Medium Trimark Armor Pump II", "a rig made for another hull"),
        ):
            seed_types(extra)
            self.refused(
                "propose_fitting",
                {
                    "eft_format": EFT.replace(
                        "\n", "\n" + f"{extra}\n" * 4, 1
                    ),
                    "name": "Overfull",
                    "note": "n",
                },
                because,
            )

    def test_a_text_with_far_too_many_modules_is_not_checked(self):
        lines = "400mm Rolled Tungsten Compact Plates\n" * 60
        self.refused(
            "propose_fitting",
            {
                "eft_format": EFT.replace("\n", "\n" + lines, 1),
                "name": "Absurd",
                "note": "n",
            },
            "can't check this fit",
        )

    def test_a_fit_the_engine_does_not_know_is_refused(self):
        category = EveCategory.objects.get(id=6)
        group = EveGroup.objects.create(
            id=999001, name="New", published=True, eve_category=category
        )
        EveType.objects.create(
            id=999002, name="Brand New Hull", published=True, eve_group=group
        )
        self.refused(
            "propose_fitting",
            {"eft_format": "[Brand New Hull, New]", "note": "why"},
            "can't check this fit",
        )

    def test_cargo_the_engine_does_not_know_does_not_stop_the_check(self):
        category = EveCategory.objects.create(
            id=22, name="Deployable", published=True
        )
        group = EveGroup.objects.create(
            id=1246, name="Mobile Depot", published=True, eve_category=category
        )
        EveType.objects.create(
            id=33474, name="Mobile Depot", published=True, eve_group=group
        )
        filed = self.filed(
            "propose_fitting",
            {
                "eft_format": EFT.replace(NAME, "Depot Punisher")
                + "\nMobile Depot x1",
                "note": "why",
            },
        )
        self.assertTrue(filed["fit_check"]["fits"])

    def test_a_module_the_engine_does_not_know_is_refused(self):
        group = EveGroup.objects.create(
            id=999001,
            name="New",
            published=True,
            eve_category=EveCategory.objects.get(id=7),
        )
        EveType.objects.create(
            id=999002, name="Brand New Module", published=True, eve_group=group
        )
        self.refused(
            "propose_fitting",
            {
                "eft_format": EFT.replace(NAME, "New Punisher").replace(
                    "\n", "\nBrand New Module\n", 1
                ),
                "note": "why",
            },
            "can't check this fit",
        )

    def test_missing_fits_and_empty_edits_are_errors(self):
        self.refused(
            "propose_fitting_change",
            {"fitting_id": 99999, "note": "why"},
            "Fitting not found",
        )
        self.refused(
            "propose_fitting_change",
            {"fitting_id": self.fitting.pk, "note": "why"},
            "Nothing changed",
        )

    # Tags ---------------------------------------------------------------

    def saved_tags(self, fitting=None):
        return EveFitting.objects.get(
            pk=(fitting or self.fitting).pk
        ).tag_slugs()

    def set_tags(self, token=None, **arguments):
        arguments.setdefault("fitting_ids", str(self.fitting.pk))
        return self.tool("set_fitting_tags", arguments, token)

    def test_tags_apply_at_once_with_no_request(self):
        self.fitting.set_tag_slugs(["nullsec", "brawl"])
        other = EveFitting.objects.create(
            name="Other", eft_format="[Punisher, Other]", ship_id=597
        )
        result = self.set_tags(
            fitting_ids=f"{self.fitting.pk}, {other.pk}",
            add="solo, kite",
            remove="brawl",
        )
        self.assertFalse(result["isError"], result)
        self.assertEqual(["kite", "nullsec", "solo"], self.saved_tags())
        self.assertEqual(["kite", "solo"], self.saved_tags(other))
        self.assertFalse(EveFittingChangeRequest.objects.exists())
        history = change_history(FITTING, self.fitting.pk)
        self.assertEqual("proposer", history[0]["actor"])
        self.assertEqual("With an AI assistant", history[0]["note"])

    def test_a_reviewer_sets_tags_too(self):
        token = self.sign_in(self.chief)["access_token"]
        self.set_tags(token, add="pve")
        self.assertEqual(["pve"], self.saved_tags())

    def test_a_wrong_tag_change_changes_nothing(self):
        for arguments, because in (
            ({"add": "solo, nope"}, "Unknown tags in add: nope"),
            ({}, "add or remove"),
            ({"add": "solo", "remove": "solo"}, "both added and removed"),
            ({"add": "solo", "fitting_ids": "x"}, "must be fitting ids"),
            (
                {"add": "solo", "fitting_ids": f"{self.fitting.pk},99999"},
                "Fitting not found: 99999",
            ),
            (
                {
                    "add": "solo",
                    "fitting_ids": ",".join(map(str, range(1, 102))),
                },
                "At most 100",
            ),
        ):
            with self.subTest(because):
                self.refused(
                    "set_fitting_tags",
                    {"fitting_ids": str(self.fitting.pk), **arguments},
                    because,
                )
                self.assertEqual([], self.saved_tags())

    def edit_on_site(self, **changes):
        response = Client().post(
            f"/api/fittings/{self.fitting.pk}/change-requests",
            json.dumps(
                {
                    "eft_format": EFT,
                    "description": "old",
                    "tags": [],
                    **changes,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.proposer)}",
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def test_the_site_saves_tags_alone_without_a_request_too(self):
        preview = self.edit_on_site(tags=["solo"], preview=True)
        self.assertFalse(preview["applied"])
        self.assertEqual([], self.saved_tags())
        self.assertTrue(self.edit_on_site(tags=["solo"])["applied"])
        self.assertEqual(["solo"], self.saved_tags())
        self.assertFalse(EveFittingChangeRequest.objects.exists())
        # As a browser sends it, and for an EFT the site no longer knows.
        EveFitting.objects.filter(pk=self.fitting.pk).update(
            eft_format=EFT + "\nRemoved Module I\n", description="a\nb"
        )
        sent = (EFT + "\nRemoved Module I").replace("\n", "\r\n")
        edit = self.edit_on_site(
            eft_format=sent, description="a\r\nb", tags=["pve"]
        )
        self.assertTrue(edit["applied"])
        EveFitting.objects.filter(pk=self.fitting.pk).update(
            eft_format=EFT, description="old"
        )
        # With anything else, the whole edit waits.
        edit = self.edit_on_site(tags=["kite"], description="new")
        self.assertEqual("pending", edit["request"]["status"])
        self.assertEqual(["pve"], self.saved_tags())

    def test_listing_fits_costs_the_same_for_one_or_many(self):
        self.fitting.set_tag_slugs(["solo"])
        for number in range(3):
            EveFitting.objects.create(
                name=f"F{number}",
                eft_format=f"[Punisher, F{number}]",
                ship_id=597,
            ).set_tag_slugs(["kite"])
        with self.assertNumQueries(2):
            rows, _ = fitting_tools.list_fittings(self.proposer, {})
        self.assertEqual(4, len(rows["fittings"]))

    def test_approving_an_older_edit_keeps_the_new_tags(self):
        self.fitting.set_tag_slugs(["nullsec"])
        self.edit_on_site(description="new guide", tags=["nullsec"])
        self.set_tags(add="solo")
        request = EveFittingChangeRequest.objects.get()
        self.site(
            self.chief,
            "post",
            f"fitting/{request.pk}/review",
            {"action": "approve"},
        )
        self.fitting.refresh_from_db()
        self.assertEqual("new guide", self.fitting.description)
        self.assertEqual(["nullsec", "solo"], self.saved_tags())

    def test_every_fit_is_listed_and_the_unsorted_ones_are_found(self):
        EveFitting.objects.create(
            name="Loose", eft_format="[Punisher, Loose]", ship_id=597
        ).set_tag_slugs(["solo", "kite"])
        self.fitting.set_tag_slugs(["nullsec"])

        def names(**arguments):
            result = self.tool("list_fittings", arguments)
            rows = result["structuredContent"]["fittings"]
            return [row["name"] for row in rows]

        self.assertCountEqual(["Loose", NAME], names())
        self.assertEqual(["Loose"], names(tag="solo"))
        self.assertEqual([NAME], names(tag="no_area"))
        self.assertEqual(["Loose"], names(search="loo"))

    def test_refits_are_proposed_changed_and_removed(self):
        refit_eft = EFT.replace(NAME, "Punisher refit")
        self.filed(
            "propose_refit",
            {
                "fitting_id": self.fitting.pk,
                "action": "create",
                "eft_format": refit_eft,
                "note": "why",
            },
        )
        self.assertFalse(EveFittingRefit.objects.exists())
        EveFittingChangeRequest.objects.all().delete()

        refit = EveFittingRefit.objects.create(
            base_fitting=self.fitting,
            name="Punisher refit",
            eft_format=refit_eft,
            description="",
        )
        self.filed(
            "propose_refit",
            {
                "fitting_id": self.fitting.pk,
                "action": "update",
                "refit_id": refit.pk,
                "description": "new text",
                "note": "why",
            },
        )
        payload = EveFittingChangeRequest.objects.get().payload
        self.assertEqual(refit_eft, payload["eft_format"])
        EveFittingChangeRequest.objects.all().delete()

        removed = self.filed(
            "propose_refit",
            {
                "fitting_id": self.fitting.pk,
                "action": "delete",
                "refit_id": refit.pk,
                "note": "why",
            },
        )
        self.assertNotIn("fit_check", removed)
        EveFittingChangeRequest.objects.all().delete()
        self.refused(
            "propose_refit",
            {
                "fitting_id": self.fitting.pk,
                "action": "delete",
                "refit_id": 99999,
                "note": "why",
            },
            "Unknown refit",
        )

    def test_a_module_swap_is_checked_in_the_fit(self):
        seed_types("1600mm Steel Plates II")
        arguments = {
            "fitting_id": self.fitting.pk,
            "action": "add",
            "preferred_module": "400mm Rolled Tungsten Compact Plates",
        }
        self.refused(
            "propose_module_substitution",
            {**arguments, "substitute_module": "1600mm Steel Plates II"},
            "doesn't fit",
        )
        self.refused(
            "propose_module_substitution",
            {**arguments, "substitute_module": "Made Up"},
            "Unknown module: Made Up",
        )
        self.refused(
            "propose_module_substitution",
            {
                **arguments,
                "preferred_module": "1600mm Steel Plates II",
                "substitute_module": "Multispectrum Coating II",
            },
            "isn't in this fit",
        )
        filed = self.filed(
            "propose_module_substitution",
            {
                **arguments,
                "substitute_module": "Multispectrum Coating II",
                "notes": "when plates run out",
            },
        )
        self.assertTrue(filed["fit_check"]["fits"])

    # Doctrines ------------------------------------------------------------

    def test_doctrines_wait_even_when_experimental(self):
        self.filed(
            "propose_doctrine",
            {
                "name": "New doctrine",
                "type": DOCTRINE_TYPE_EXPERIMENTAL,
                "support": str(self.fitting.pk),
                "note": "why",
            },
        )
        self.assertFalse(
            EveDoctrine.objects.filter(name="New doctrine").exists()
        )
        EveDoctrineChangeRequest.objects.all().delete()

        experimental = EveDoctrine.objects.create(
            name="Exp", type=DOCTRINE_TYPE_EXPERIMENTAL, description="d"
        )
        self.filed(
            "propose_doctrine_change",
            {
                "doctrine_id": experimental.pk,
                "description": "new",
                "note": "why",
            },
        )
        experimental.refresh_from_db()
        self.assertEqual("d", experimental.description)

    def test_a_doctrine_edit_moves_fits_and_keeps_the_rest(self):
        other = EveFitting.objects.create(
            name="Other",
            eft_format=EFT.replace(NAME, "Other"),
            ship_id=597,
            description="",
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=other, role="alts"
        )
        self.filed(
            "propose_doctrine_change",
            {
                "doctrine_id": self.doctrine.pk,
                "primary": "",
                "support": f"{self.fitting.pk}",
                "note": "why",
            },
        )
        composition = EveDoctrineChangeRequest.objects.get().payload[
            "composition"
        ]
        self.assertEqual([], composition["primary"])
        self.assertEqual([self.fitting.pk], composition["support"])
        self.assertEqual([other.pk], composition["alts"])

    def test_wrong_fitting_ids_are_refused(self):
        for value, because in (("abc", "fitting ids"), ("99999", "Unknown")):
            with self.subTest(value):
                self.refused(
                    "propose_doctrine_change",
                    {
                        "doctrine_id": self.doctrine.pk,
                        "primary": value,
                        "note": "why",
                    },
                    because,
                )

    # Where a doctrine is flown from ----------------------------------------

    def location(self, name, **values):
        # Structure ids have 13 digits.
        return EveLocation.objects.create(
            location_id=1_022_167_642_000 + EveLocation.all_objects.count(),
            location_name=name,
            solar_system_id=30002537,
            solar_system_name=name.split(" ", maxsplit=1)[0],
            **{"audience": EveLocation.AUDIENCE_PUBLIC, **values},
        )

    def propose_locations(self, locations):
        filed = self.filed(
            "propose_doctrine_change",
            {
                "doctrine_id": self.doctrine.pk,
                "locations": locations,
                "note": "why",
            },
        )
        return filed["change_request"], EveDoctrineChangeRequest.objects.get()

    def approve(self, row):
        response = self.site(
            self.chief,
            "post",
            f"doctrine/{row.pk}/review",
            {"action": "approve"},
        )
        self.assertEqual(200, response.status_code, response.content)

    def flown_from(self, doctrine):
        return set(doctrine.locations.values_list("location_name", flat=True))

    def test_a_new_doctrine_names_where_it_is_flown_from(self):
        amamake = self.location("Amamake - Keepstar")
        auga = self.location("Auga - Fortizar")
        request = self.filed(
            "propose_doctrine",
            {
                "name": "New doctrine",
                "type": DOCTRINE_TYPE_STRATEGIC,
                "primary": str(self.fitting.pk),
                "locations": f"{amamake.pk}, {auga.pk}, {auga.pk}",
                "note": "why",
            },
        )["change_request"]
        self.assertIn(
            {
                "field": "location_ids",
                "label": "staging locations",
                "lines": [
                    {"kind": "add", "text": "Amamake - Keepstar"},
                    {"kind": "add", "text": "Auga - Fortizar"},
                ],
            },
            request["diffs"],
        )
        self.approve(EveDoctrineChangeRequest.objects.get())
        self.assertEqual(
            {"Amamake - Keepstar", "Auga - Fortizar"},
            self.flown_from(EveDoctrine.objects.get(name="New doctrine")),
        )

    def test_a_change_replaces_the_locations_once_approved(self):
        kept = self.location("Amamake - Keepstar")
        old = self.location("Auga - Fortizar")
        new = self.location("Huola - Fortizar")
        self.doctrine.locations.set([kept, old])
        request, row = self.propose_locations(f"{kept.pk}, {new.pk}")
        self.assertEqual(
            [
                {
                    "field": "location_ids",
                    "label": "staging locations",
                    "lines": [
                        {"kind": "del", "text": "Auga - Fortizar"},
                        {"kind": "add", "text": "Huola - Fortizar"},
                    ],
                }
            ],
            request["diffs"],
        )
        self.assertEqual(
            {"Amamake - Keepstar", "Auga - Fortizar"},
            self.flown_from(self.doctrine),
        )
        self.approve(row)
        self.assertEqual(
            {"Amamake - Keepstar", "Huola - Fortizar"},
            self.flown_from(self.doctrine),
        )

    def test_an_experimental_doctrines_locations_wait_too(self):
        self.doctrine.type = DOCTRINE_TYPE_EXPERIMENTAL
        self.doctrine.save()
        self.propose_locations(str(self.location("Amamake - Keepstar").pk))
        self.assertEqual(set(), self.flown_from(self.doctrine))

    def test_left_out_keeps_the_locations_and_empty_clears_them(self):
        self.doctrine.locations.set([self.location("Amamake - Keepstar")])
        request = self.filed(
            "propose_doctrine_change",
            {
                "doctrine_id": self.doctrine.pk,
                "description": "new",
                "note": "why",
            },
        )["change_request"]
        self.assertEqual(
            ["description"], [diff["field"] for diff in request["diffs"]]
        )
        self.approve(EveDoctrineChangeRequest.objects.get())
        self.assertEqual(
            {"Amamake - Keepstar"}, self.flown_from(self.doctrine)
        )
        EveDoctrineChangeRequest.objects.all().delete()

        _, row = self.propose_locations("")
        self.approve(row)
        self.assertEqual(set(), self.flown_from(self.doctrine))

    def test_a_location_the_pilot_cannot_use_is_refused(self):
        retired = self.location("Auga - Fortizar")
        retired.delete()
        hidden = self.location(
            "Siseide - Fortizar", audience=EveLocation.AUDIENCE_GROUPS
        )
        # On the doctrine already: naming it must not tell that it is there.
        self.doctrine.locations.set([hidden])
        for value, because in (
            ("Amamake", "must be location ids"),
            ("9" * 30, "must be location ids"),
            ("99999", "Unknown location: 99999"),
            (str(retired.pk), f"Unknown location: {retired.pk}"),
            (str(hidden.pk), f"Unknown location: {hidden.pk}"),
        ):
            for name, arguments in (
                ("propose_doctrine_change", {"doctrine_id": self.doctrine.pk}),
                (
                    "propose_doctrine",
                    {"name": "New", "type": DOCTRINE_TYPE_STRATEGIC},
                ),
            ):
                with self.subTest(name, value=value):
                    self.refused(
                        name,
                        {**arguments, "locations": value, "note": "why"},
                        because,
                    )

    def test_a_hidden_location_is_kept_and_never_named(self):
        hidden = self.location(
            "Siseide - Fortizar", audience=EveLocation.AUDIENCE_GROUPS
        )
        seen = self.location("Amamake - Keepstar")
        self.doctrine.locations.set([hidden, seen])
        request, row = self.propose_locations("")
        self.assertEqual(
            [{"kind": "del", "text": "Amamake - Keepstar"}],
            request["diffs"][0]["lines"],
        )
        self.assertNotIn("Siseide", json.dumps(request))
        self.assertNotIn(str(hidden.pk), json.dumps(request))
        self.approve(row)
        self.assertEqual(
            {"Siseide - Fortizar"}, self.flown_from(self.doctrine)
        )

    def test_the_queue_names_only_locations_its_reader_may_see(self):
        hidden = self.location(
            "Siseide - Fortizar", audience=EveLocation.AUDIENCE_GROUPS
        )
        _, row = self.propose_locations(
            str(self.location("Amamake - Keepstar").pk)
        )
        # As somebody who may see it would have proposed it.
        row.payload["location_ids"].append(hidden.pk)
        row.save()
        listed = json.dumps(
            self.tool("list_change_requests")["structuredContent"]
        )
        self.assertIn("Amamake - Keepstar", listed)
        self.assertIn("A hidden or retired location", listed)
        self.assertNotIn("Siseide", listed)

    def test_reading_a_doctrine_names_its_locations(self):
        seen = self.location("Amamake - Keepstar")
        self.doctrine.locations.set(
            [
                seen,
                self.location(
                    "Siseide - Fortizar", audience=EveLocation.AUDIENCE_GROUPS
                ),
            ]
        )
        doctrine = self.tool(
            "get_doctrine", {"doctrine_id": self.doctrine.pk}
        )["structuredContent"]
        self.assertEqual([seen.pk], doctrine["location_ids"])
        self.assertEqual(
            [{"id": seen.pk, "name": "Amamake - Keepstar"}],
            doctrine["locations"],
        )

    # Review ---------------------------------------------------------------

    def propose_rename(self):
        return self.filed(
            "propose_fitting_change",
            {
                "fitting_id": self.fitting.pk,
                "name": "Renamed",
                "note": "why",
            },
        )["change_request"]["id"]

    def test_an_assistant_never_reviews_what_an_assistant_proposed(self):
        request_id = self.propose_rename()
        for user in (self.chief, self.superuser()):
            token = self.sign_in(user)["access_token"]
            queue = self.tool("list_change_requests", token=token)
            row = queue["structuredContent"]["change_requests"][0]
            self.assertFalse(row["can_review"])
            for action in ("approve", "reject"):
                with self.subTest(user=user.username, action=action):
                    reply = self.tool(
                        "review_change_request",
                        {
                            "kind": "fitting",
                            "request_id": request_id,
                            "action": action,
                        },
                        token=token,
                    )
                    self.assertTrue(reply["isError"])
                    self.assertIn(
                        "/ships/doctrines/review/", reply["content"][0]["text"]
                    )
        self.assertEqual(
            "pending", EveFittingChangeRequest.objects.get().status
        )

    def test_retiring_waits_for_a_person_on_the_site(self):
        for kind, row in (
            ("doctrine", self.doctrine),
            ("fitting", self.fitting),
        ):
            with self.subTest(kind=kind):
                args = {"kind": kind, "id": row.pk, "note": "Nobody flies it"}
                filed = self.filed("propose_retirement", args)
                again = self.tool("propose_retirement", args)
                self.assertTrue(again["isError"])
                live = type(row).objects.filter(pk=row.pk)
                self.assertTrue(live.exists())
                approved = self.site(
                    self.chief,
                    "post",
                    f"{kind}/{filed['change_request']['id']}/review",
                    {"action": "approve"},
                )
                self.assertEqual(200, approved.status_code, approved.content)
                self.assertFalse(live.exists())

    def test_a_retirement_needs_a_live_thing_and_a_reason(self):
        for args, because in (
            ({"kind": "doctrine", "id": 9999, "note": "x"}, "not found"),
            ({"kind": "fitting", "id": 9999, "note": "x"}, "not found"),
            (
                {"kind": "fitting", "id": self.fitting.pk, "note": " "},
                "Say why",
            ),
        ):
            with self.subTest(args=args):
                self.refused("propose_retirement", args, because)

    def test_a_person_approves_it_on_the_site(self):
        request_id = self.propose_rename()
        detail = self.site(self.chief, "get", f"fitting/{request_id}")
        self.assertEqual(200, detail.status_code)
        self.assertEqual("assistant", detail.json()["submitted_via"])
        self.assertTrue(detail.json()["can_review"])
        self.assertTrue(detail.json()["fit_check"]["fits"])
        approved = self.site(
            self.chief,
            "post",
            f"fitting/{request_id}/review",
            {"action": "approve"},
        )
        self.assertEqual(200, approved.status_code)
        self.fitting.refresh_from_db()
        self.assertEqual("Renamed", self.fitting.name)

    def test_only_the_proposer_withdraws(self):
        request_id = self.propose_rename()
        arguments = {"kind": "fitting", "request_id": request_id}
        admin = self.sign_in(self.superuser())["access_token"]
        reply = self.tool("withdraw_proposal", arguments, token=admin)
        self.assertTrue(reply["isError"])
        mine = self.tool("withdraw_proposal", arguments)
        self.assertEqual("cancelled", mine["structuredContent"]["status"])

    def test_the_detail_is_for_proposers_and_reviewers(self):
        request_id = self.propose_rename()
        stranger = User.objects.create(username="stranger")
        for user, path, status in (
            (stranger, f"fitting/{request_id}", 403),
            (self.chief, "fitting/99999", 404),
            (self.chief, f"other/{request_id}", 400),
        ):
            with self.subTest(path=path, status=status):
                self.assertEqual(
                    status, self.site(user, "get", path).status_code
                )

import json
from io import StringIO
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.models import Permission, User
from django.core.management import call_command
from django.test import Client

from app.test import TestCase
from eveonline.admin import EveLocationAdmin
from eveonline.models import EveCharacter, EveCharacterAsset, EveLocation
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
    get_user_feature_codes,
)
from groups.models import UserCommunityStatus
from structures import locations as svc
from structures.models import LocationChange, LocationSubmission
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)
from users.helpers import get_user_permissions

SCAN = """Amamake - Police Weapons Facility
Standup XL-Set Ship Manufacturing Efficiency I
Standup XL-Set Thukker Structure and Component Manufacturing Efficiency
Standup XL-Set Laboratory Optimization I
Standup Manufacturing Plant I
Standup Cloning Center I
Standup Stasis Webifier I
Reinforces 20:00"""


class ParsePasteTestCase(TestCase):
    def test_reads_name_fitting_and_reinforce(self):
        parsed = svc.parse_paste(SCAN)
        self.assertEqual(parsed.name, "Amamake - Police Weapons Facility")
        self.assertEqual(parsed.solar_system_name, "Amamake")
        self.assertEqual(parsed.reinforce_hour, 20)
        self.assertEqual(parsed.parts, ["name", "fitting", "reinforce"])
        slots = [m.slot for m in parsed.modules]
        self.assertEqual(slots.count("rig"), 3)
        self.assertEqual(slots.count("service"), 2)
        self.assertEqual(slots.count("defense"), 1)
        labels = [m.label for m in parsed.modules if m.slot == "rig"]
        self.assertEqual(
            labels, ["Ship ME", "Capital components", "Research & invention"]
        )
        self.assertEqual(
            {m.size for m in parsed.modules if m.slot == "rig"}, {"XL"}
        )

    def test_reads_dscan_line(self):
        parsed = svc.parse_paste(
            "35827\tAmamake - Police Weapons Facility\tSotiyo\t12 km"
        )
        self.assertEqual(parsed.type_id, 35827)
        self.assertEqual(parsed.name, "Amamake - Police Weapons Facility")
        self.assertEqual(parsed.parts, ["dscan"])

    def test_strips_selected_item_tail(self):
        parsed = svc.parse_paste(
            "Sosala - WATERMELLON 0 m Reinforced until 2024.06.23 23:20:58"
        )
        self.assertEqual(parsed.name, "Sosala - WATERMELLON")

    def test_rig_labels(self):
        self.assertEqual(
            svc.classify_module("Standup L-Set Reactor Efficiency II").label,
            "Reactor II",
        )
        self.assertEqual(
            svc.classify_module(
                "Standup M-Set Asteroid Ore Grading Processor I"
            ).label,
            "Ore grading",
        )

    def test_rig_groups(self):
        cases = {
            "Standup XL-Set Capital Ship Manufacturing Efficiency I": "capital_production",
            "Standup L-Set Basic Capital Component Manufacturing Efficiency I": "capital_production",
            "Standup M-Set Basic Large Ship Manufacturing Material Efficiency I": "subcap_production",
            "Standup M-Set Equipment Manufacturing Material Efficiency II": "module_production",
            "Standup M-Set Composite Reactor Material Efficiency I": "composite_reactions",
            "Standup M-Set Moon Ore Grading Processor I": "grading",
            "Standup M-Set Reprocessing Monitor I": "reprocessing",
            "Standup M-Set Thermal Armor Reinforcer I": "",
        }
        for name, group in cases.items():
            with self.subTest(name=name):
                self.assertEqual(svc.rig_group(name), group)


class LocationApiTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.location = EveLocation.objects.create(
            location_id=1022167642188,
            location_name="Amamake - 5 times nearly AT winners",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            short_name="Amamake",
            is_structure=True,
            staging_active=True,
            freight_active=True,
            audience=EveLocation.AUDIENCE_ALLIANCE,
        )
        self.public = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            audience=EveLocation.AUDIENCE_PUBLIC,
        )

    def _grant(self, codename, app_label):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename=codename, content_type__app_label=app_label
            )
        )
        clear_feature_cache()

    def _auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def test_station_card_shows_esi_services(self):
        stations = {
            60003760: (1529, ["market", "cloning", "insurance", "labratory"])
        }
        with patch(
            "structures.location_router._stations", return_value=stations
        ):
            response = self.client.get("/api/structures/locations")
        card = response.json()["locations"][0]
        self.assertEqual(
            [m["label"] for m in card["service_modules"]],
            ["Clone bay", "Research", "Market"],
        )
        self.assertTrue(card["industry"])

    def test_signed_out_sees_public_only(self):
        response = self.client.get("/api/structures/locations")
        self.assertEqual(response.status_code, 200)
        names = [row["short_name"] for row in response.json()["locations"]]
        self.assertEqual(names, ["Jita"])

    def test_new_locations_are_public(self):
        location = EveLocation.objects.create(
            location_id=60008494,
            location_name="Amarr VIII (Oris) - Emperor Family Academy",
            solar_system_id=30002187,
            solar_system_name="Amarr",
            short_name="Amarr",
        )
        self.assertEqual(location.audience, EveLocation.AUDIENCE_PUBLIC)
        response = self.client.get("/api/structures/locations")
        names = [row["short_name"] for row in response.json()["locations"]]
        self.assertIn("Amarr", names)

    def test_migration_opens_default_alliance_locations(self):
        # pylint: disable=import-outside-toplevel
        from importlib import import_module

        from django.apps import apps

        migration = import_module(
            "eveonline.migrations.0119_locations_public_by_default"
        )
        chosen = EveLocation.objects.create(
            location_id=60008494,
            location_name="Amarr VIII (Oris) - Emperor Family Academy",
            solar_system_id=30002187,
            solar_system_name="Amarr",
            short_name="Amarr",
            audience=EveLocation.AUDIENCE_ALLIANCE,
        )
        LocationChange.objects.create(
            location=chosen,
            kind="audience",
            summary="changed who can see it",
        )
        migration.open_default_alliance_locations(apps, None)
        self.location.refresh_from_db()
        chosen.refresh_from_db()
        self.assertEqual(self.location.audience, EveLocation.AUDIENCE_PUBLIC)
        self.assertEqual(chosen.audience, EveLocation.AUDIENCE_ALLIANCE)

    def test_alliance_sees_alliance_locations_and_holdings(self):
        self._grant("view_evestructure", "structures")
        character = EveCharacter.objects.create(
            character_id=91000001, character_name="Pilot", user=self.user
        )
        EveCharacterAsset.objects.create(
            character=character,
            type_id=587,
            type_name="Rifter",
            location_id=self.location.location_id,
            location_name=self.location.location_name,
        )
        response = self.client.get("/api/structures/locations", **self._auth())
        rows = {row["short_name"]: row for row in response.json()["locations"]}
        self.assertIn("Amamake", rows)
        self.assertTrue(rows["Amamake"]["staging"])
        self.assertFalse(rows["Amamake"]["deployment"])
        self.assertEqual(rows["Amamake"]["you"]["items"], 1)
        self.assertTrue(response.json()["can_add"])
        self.assertFalse(response.json()["can_manage"])

    def test_parse_finds_listed_location(self):
        self._grant("view_evestructure", "structures")
        response = self.client.post(
            "/api/structures/locations/parse",
            data=json.dumps({"text": "Amamake - 5 times nearly AT winners"}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["match"]["status"], "listed")

    def test_parse_finds_id_from_assets(self):
        self._grant("view_evestructure", "structures")
        character = EveCharacter.objects.create(
            character_id=91000002, character_name="Other"
        )
        EveCharacterAsset.objects.create(
            character=character,
            type_id=587,
            type_name="Rifter",
            location_id=1035466617946,
            location_name="Amamake - Police Weapons Facility",
        )
        response = self.client.post(
            "/api/structures/locations/parse",
            data=json.dumps({"text": SCAN}),
            content_type="application/json",
            **self._auth(),
        )
        match = response.json()["match"]
        self.assertEqual(match["status"], "found")
        self.assertEqual(match["source"], "assets")
        self.assertEqual(match["location_id"], 1035466617946)

    @patch(
        "structures.locations._search_with_characters", return_value=(None, "")
    )
    def test_parse_without_id(self, search):
        self._grant("view_evestructure", "structures")
        response = self.client.post(
            "/api/structures/locations/parse",
            data=json.dumps({"text": "Raa - Ru Coalition Hub"}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.json()["match"]["status"], "none")

    @patch("structures.locations._solar_system_id", return_value=30002537)
    def test_submit_and_approve(self, system):
        self._grant("view_evestructure", "structures")
        response = self.client.post(
            "/api/structures/locations/submissions",
            data=json.dumps(
                {
                    "paste_text": SCAN,
                    "name": "Amamake - Police Weapons Facility",
                    "location_id": 1035466617946,
                    "id_source": "assets",
                    "type_id": 35827,
                    "short_name": "Amamake - PWF",
                    "good_for": ["industry"],
                }
            ),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 201)
        submission_id = response.json()["id"]
        self.assertEqual(response.json()["rig_count"], 3)

        # Pilots can't approve.
        response = self.client.post(
            f"/api/structures/locations/submissions/{submission_id}/approve",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 403)

        self._grant("change_evelocation", "eveonline")
        response = self.client.get(
            "/api/structures/locations/manage/overview", **self._auth()
        )
        self.assertEqual(len(response.json()["submissions"]), 1)

        response = self.client.post(
            f"/api/structures/locations/submissions/{submission_id}/approve",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        location = EveLocation.objects.get(location_id=1035466617946)
        self.assertEqual(location.audience, EveLocation.AUDIENCE_PUBLIC)
        self.assertEqual(location.type_id, 35827)
        self.assertEqual(location.reinforce_hour, 20)
        self.assertEqual(len(location.fitting), 6)
        self.assertEqual(location.short_name, "Amamake - PWF")
        kinds = list(
            LocationChange.objects.filter(location=location).values_list(
                "kind", flat=True
            )
        )
        self.assertCountEqual(kinds, ["added", "fitting", "approved"])
        self.assertEqual(
            LocationSubmission.objects.get(id=submission_id).status,
            LocationSubmission.STATUS_APPROVED,
        )

    def test_cannot_approve_without_id(self):
        self._grant("change_evelocation", "eveonline")
        row = LocationSubmission.objects.create(
            name="Raa - Ru Coalition Hub", submitted_by=self.user
        )
        response = self.client.post(
            f"/api/structures/locations/submissions/{row.id}/approve",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 400)

    def test_patch_records_history(self):
        self._grant("change_evelocation", "eveonline")
        response = self.client.patch(
            f"/api/structures/locations/{self.location.location_id}",
            data=json.dumps(
                {
                    "description": "Home",
                    "audience": "public",
                    "fleets_active": True,
                    "reinforce_hour": 19,
                }
            ),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        self.location.refresh_from_db()
        self.assertEqual(self.location.audience, "public")
        self.assertTrue(self.location.fleets_active)
        summaries = list(
            LocationChange.objects.filter(location=self.location).values_list(
                "summary", flat=True
            )
        )
        self.assertIn("edited About", summaries)
        self.assertIn("changed who can see it", summaries)
        self.assertIn("turned on Fleet form-up", summaries)
        detail = response.json()
        self.assertEqual(len(detail["changes"]), len(summaries))

    def test_deployment_flag_and_rig_groups_on_cards(self):
        self._grant("view_evestructure", "structures")
        self._grant("change_evelocation", "eveonline")
        self.public.fitting = [
            {
                "name": "Standup L-Set Equipment Manufacturing Efficiency I",
                "slot": "rig",
                "size": "L",
                "label": "Equipment",
            }
        ]
        self.public.save()
        response = self.client.patch(
            f"/api/structures/locations/{self.public.location_id}",
            data=json.dumps({"deployment_active": True}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        self.public.refresh_from_db()
        self.assertTrue(self.public.deployment_active)
        self.assertTrue(
            LocationChange.objects.filter(
                location=self.public, summary="turned on Deployment"
            ).exists()
        )
        rows = {
            row["short_name"]: row
            for row in self.client.get(
                "/api/structures/locations", **self._auth()
            ).json()["locations"]
        }
        self.assertTrue(rows["Jita"]["deployment"])
        self.assertEqual(rows["Jita"]["rigs"][0]["group"], "module_production")
        self.assertEqual(list(rows)[:2], ["Amamake", "Jita"])

    def test_patch_links_deployment_to_campaign(self):
        # pylint: disable=import-outside-toplevel
        from campaigns.tests.helpers import make_campaign

        campaign = make_campaign()
        self._grant("change_evelocation", "eveonline")
        url = f"/api/structures/locations/{self.public.location_id}"
        response = self.client.patch(
            url,
            data=json.dumps(
                {
                    "deployment_active": True,
                    "deployment_campaign_id": campaign.id,
                }
            ),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["deployment_campaign"],
            {"id": campaign.id, "slug": "test-push", "name": "Test Push"},
        )
        self.assertTrue(
            LocationChange.objects.filter(
                location=self.public,
                summary="linked the deployment to Test Push",
            ).exists()
        )
        response = self.client.patch(
            url,
            data=json.dumps({"clear_deployment_campaign": True}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertIsNone(response.json()["deployment_campaign"])

    def test_campaign_link_is_for_managers_only(self):
        # pylint: disable=import-outside-toplevel
        from campaigns.tests.helpers import make_campaign

        self.public.deployment_campaign = make_campaign()
        self.public.save()
        body = self.client.get(
            f"/api/structures/locations/{self.public.location_id}"
        ).json()
        self.assertIsNone(body["deployment_campaign"])

    def test_patch_rejects_unknown_campaign(self):
        self._grant("change_evelocation", "eveonline")
        response = self.client.patch(
            f"/api/structures/locations/{self.public.location_id}",
            data=json.dumps({"deployment_campaign_id": 999999}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 400)

    def _forward(self, **fields):
        return EveLocation.objects.create(
            location_id=1049588174021,
            location_name="Huola - Forward Operating Base",
            solar_system_id=30003067,
            solar_system_name="Huola",
            short_name="Huola FOB",
            is_structure=True,
            audience=EveLocation.AUDIENCE_ALLIANCE,
            **fields,
        )

    def test_patch_refuses_a_second_deployment(self):
        """One deployment at a time (owner decision 2026-12-07)."""
        self._forward(deployment_active=True)
        self._grant("change_evelocation", "eveonline")
        response = self.client.patch(
            f"/api/structures/locations/{self.public.location_id}",
            data=json.dumps({"deployment_active": True, "description": "x"}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("Huola FOB", response.json()["detail"])
        self.public.refresh_from_db()
        self.assertFalse(self.public.deployment_active)
        self.assertEqual(self.public.description, "")
        self.assertFalse(
            LocationChange.objects.filter(location=self.public).exists()
        )

    def test_patch_turns_deployment_on_under_a_row_lock(self):
        """Two requests at once can't both win: the check locks the rows."""
        # pylint: disable=import-outside-toplevel
        from django.db.models.query import QuerySet

        self._grant("change_evelocation", "eveonline")
        real = QuerySet.select_for_update
        with patch.object(
            QuerySet, "select_for_update", autospec=True, side_effect=real
        ) as locked:
            response = self.client.patch(
                f"/api/structures/locations/{self.public.location_id}",
                data=json.dumps({"deployment_active": True}),
                content_type="application/json",
                **self._auth(),
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            any(
                call.args[0].model is EveLocation for call in locked.mock_calls
            )
        )

    def test_patch_tolerates_existing_extra_deployments(self):
        """Old data with two deployments still edits; only new ones are refused."""
        forward = self._forward(deployment_active=True)
        self.public.deployment_active = True
        self.public.save()
        self._grant("change_evelocation", "eveonline")
        url = f"/api/structures/locations/{self.public.location_id}"
        response = self.client.patch(
            url,
            data=json.dumps({"deployment_active": True, "description": "y"}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.patch(
            f"/api/structures/locations/{forward.location_id}",
            data=json.dumps({"deployment_active": False}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        forward.refresh_from_db()
        self.assertFalse(forward.deployment_active)
        stagings = self.client.get(
            "/api/structures/locations/stagings", **self._auth()
        )
        self.assertEqual(stagings.status_code, 200)

    def test_admin_form_refuses_a_second_deployment(self):
        # pylint: disable=import-outside-toplevel
        from django.forms.models import model_to_dict

        self._forward(deployment_active=True)
        data = model_to_dict(self.public)
        data["deployment_active"] = True
        data = {k: v for k, v in data.items() if v is not None}
        form = EveLocationAdmin.EveLocationAdminForm(
            data=data, instance=self.public
        )
        self.assertFalse(form.is_valid())
        self.assertIn("Huola FOB", str(form.errors["deployment_active"]))

    def test_patch_needs_manage(self):
        self._grant("view_evestructure", "structures")
        response = self.client.patch(
            f"/api/structures/locations/{self.location.location_id}",
            data=json.dumps({"description": "x"}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 403)

    def test_new_fitting_records_diff(self):
        self._grant("view_evestructure", "structures")
        self.location.fitting = svc.modules_as_json(
            svc.parse_paste(SCAN).modules[:2]
        )
        self.location.save()
        response = self.client.post(
            f"/api/structures/locations/{self.location.location_id}/fitting",
            data=json.dumps({"text": SCAN}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        change = LocationChange.objects.get(
            location=self.location, kind="fitting"
        )
        self.assertEqual(len(change.details["added"]), 4)

    def _paste(self, text):
        self._grant("view_evestructure", "structures")
        return self.client.post(
            f"/api/structures/locations/{self.location.location_id}/fitting",
            data=json.dumps({"text": text}),
            content_type="application/json",
            **self._auth(),
        )

    def _dscan(self, name, type_id=35827):
        return f"{type_id}\t{name}\tSotiyo\t12 km\n{SCAN}"

    def _type_of_location(self, type_id=None):
        EveLocation.objects.filter(pk=self.location.pk).update(
            type_id=type_id, is_structure=True
        )
        self.location.refresh_from_db()

    def test_a_dscan_line_sets_a_missing_structure_type(self):
        self._type_of_location(None)
        response = self._paste(self._dscan(self.location.location_name))
        self.assertEqual(response.status_code, 200)
        self.location.refresh_from_db()
        self.assertEqual(self.location.type_id, 35827)
        change = LocationChange.objects.get(
            location=self.location, kind="fitting"
        )
        self.assertIn("Sotiyo", change.summary)

    def test_a_dscan_line_never_changes_a_known_type(self):
        self._type_of_location(35832)
        response = self._paste(self._dscan(self.location.location_name))
        self.assertEqual(response.status_code, 200)
        self.location.refresh_from_db()
        self.assertEqual(self.location.type_id, 35832)

    def test_another_structures_dscan_line_is_refused(self):
        self._type_of_location(None)
        response = self._paste(self._dscan("Auga - Some Other Place"))
        self.assertEqual(response.status_code, 400)
        self.location.refresh_from_db()
        self.assertIsNone(self.location.type_id)
        self.assertFalse(self.location.fitting)

    def test_a_dscan_line_of_no_structure_sets_nothing(self):
        self._type_of_location(None)
        response = self._paste(self._dscan(self.location.location_name, 587))
        self.assertEqual(response.status_code, 200)
        self.location.refresh_from_db()
        self.assertIsNone(self.location.type_id)

    def test_a_full_dscan_takes_the_type_from_this_structures_line(self):
        own = f"35827\t{self.location.location_name}\tSotiyo\t12 km"
        other = "35833\tAuga - Some Other Place\tFortizar\t200 km"
        for label, text in (
            ("own line first", f"{own}\n{other}\n{SCAN}"),
            ("own line last", f"{other}\n{own}\n{SCAN}"),
            ("scan first", f"{SCAN}\nRigs as of today\n{own}"),
        ):
            with self.subTest(label):
                self._type_of_location(None)
                response = self._paste(text)
                self.assertEqual(response.status_code, 200)
                self.location.refresh_from_db()
                self.assertEqual(self.location.type_id, 35827)

    def test_this_structures_name_does_not_vouch_for_another_line(self):
        self._type_of_location(None)
        response = self._paste(
            f"{self.location.location_name}\n"
            f"35833\tAuga - Some Other Place\tFortizar\t200 km\n{SCAN}"
        )
        self.assertEqual(response.status_code, 400)
        self.location.refresh_from_db()
        self.assertIsNone(self.location.type_id)

    def _patch_type(self, **data):
        return self.client.patch(
            f"/api/structures/locations/{self.location.location_id}",
            data=json.dumps(data),
            content_type="application/json",
            **self._auth(),
        )

    def test_a_manager_can_change_or_clear_the_structure_type(self):
        self._type_of_location(35834)
        self._grant("change_evelocation", "eveonline")
        for data, expected, words in (
            ({"type_id": 35827}, 35827, "Sotiyo"),
            ({"clear_type_id": True}, None, "cleared"),
        ):
            with self.subTest(data=data):
                response = self._patch_type(**data)
                self.assertEqual(response.status_code, 200, response.content)
                self.location.refresh_from_db()
                self.assertEqual(self.location.type_id, expected)
                change = LocationChange.objects.filter(
                    location=self.location, kind="details"
                ).latest("id")
                self.assertIn(words, change.summary)

    def test_only_structure_types_and_only_managers(self):
        self._type_of_location(35827)
        self._grant("view_evestructure", "structures")
        self.assertEqual(self._patch_type(type_id=35832).status_code, 403)
        self._grant("change_evelocation", "eveonline")
        self.assertEqual(self._patch_type(type_id=587).status_code, 400)
        self.location.refresh_from_db()
        self.assertEqual(self.location.type_id, 35827)

    def test_the_admin_can_edit_the_structure_type(self):
        fields = [
            field
            for _, options in EveLocationAdmin(
                EveLocation, admin.site
            ).fieldsets
            for field in options["fields"]
        ]
        self.assertIn("type_id", fields)

    def test_attention_flags_rigs_without_a_structure_type(self):
        def flagged(**fields):
            EveLocation.objects.filter(pk=self.location.pk).update(**fields)
            return [
                item["location_id"]
                for item in svc.attention_items(EveLocation.objects.all())
                if item["kind"] == "no_structure_type"
            ]

        rig = [{"name": "Standup XL-Set Laboratory", "slot": "rig"}]
        service = [{"name": "Standup Cloning Center I", "slot": "service"}]
        mine = [self.location.location_id]
        self.assertEqual(
            flagged(is_structure=True, type_id=None, fitting=rig), mine
        )
        self.assertEqual(flagged(type_id=35827), [])
        self.assertEqual(flagged(type_id=None, fitting=service), [])
        self.assertEqual(flagged(fitting=rig, is_structure=False), [])

    def test_attention_flags_duplicate_short_names(self):
        EveLocation.objects.create(
            location_id=1051465618860,
            location_name="R-6KYM - DO NOT USE",
            solar_system_id=1,
            solar_system_name="R-6KYM",
            short_name="R-6KYM",
        )
        EveLocation.objects.create(
            location_id=1053229023468,
            location_name="R-6KYM - Casper Anchored It",
            solar_system_id=1,
            solar_system_name="R-6KYM",
            short_name="R-6KYM",
        )
        items = svc.attention_items(EveLocation.objects.all())
        self.assertIn("duplicate_short_name", [item["kind"] for item in items])


class RetireLocationTestCase(TestCase):
    """Retiring hides a location without touching what points at it, and
    approving the same structure again brings the same row back."""

    def setUp(self):
        super().setUp()
        self.client = Client()
        self.staging = EveLocation.objects.create(
            location_id=1022167642188,
            location_name="Amamake - 5 times nearly AT winners",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            short_name="Amamake",
            is_structure=True,
            staging_active=True,
            freight_active=True,
        )
        self.spoke = EveLocation.objects.create(
            location_id=1035466617946,
            location_name="Auga - Old Spoke",
            solar_system_id=30002538,
            solar_system_name="Auga",
            short_name="Auga",
            is_structure=True,
            freight_active=True,
            fleets_active=True,
            market_active=True,
            prices_active=True,
        )

    def _manager(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename="change_evelocation",
                content_type__app_label="eveonline",
            )
        )
        clear_feature_cache()

    def _retire(self, location_id):
        return self.client.post(
            f"/api/structures/locations/{location_id}/retire",
            data=json.dumps({"reason": "Unanchoring"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_needs_manage(self):
        self.assertEqual(self._retire(self.spoke.location_id).status_code, 403)
        self.assertTrue(EveLocation.objects.filter(pk=self.spoke.pk).exists())

    def test_staging_cannot_be_retired(self):
        self._manager()
        self.assertEqual(
            self._retire(self.staging.location_id).status_code, 400
        )
        self.assertTrue(
            EveLocation.objects.filter(pk=self.staging.pk).exists()
        )

    def test_retire_keeps_fleets_and_stops_routes(self):
        # pylint: disable=import-outside-toplevel
        from fleets.models import EveFleet
        from freight.models import EveFreightRoute
        from fittings.helpers.change_request_display import (
            _location_name_map,
        )

        self._manager()
        fleet = EveFleet.objects.create(
            start_time="2026-11-01T19:00:00Z",
            description="Old roam",
            type="training",
            status="complete",
            created_by=self.user,
            location=self.spoke,
        )
        route = EveFreightRoute.objects.create(
            origin_location=self.staging, destination_location=self.spoke
        )

        response = self._retire(self.spoke.location_id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Auga - Old Spoke")

        # Gone from the site and the manage list.
        self.assertFalse(EveLocation.objects.filter(pk=self.spoke.pk).exists())
        overview = self.client.get(
            "/api/structures/locations/manage/overview",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        ).json()
        self.assertNotIn(
            self.spoke.location_id,
            [row["location_id"] for row in overview["locations"]],
        )
        self.assertEqual(
            self.client.get(
                f"/api/structures/locations/{self.spoke.location_id}"
            ).status_code,
            404,
        )

        # Still there for the fleet and for name lookups.
        fleet = EveFleet.objects.get(pk=fleet.pk)
        self.assertEqual(fleet.location_id, self.spoke.location_id)
        self.assertEqual(fleet.location.location_name, "Auga - Old Spoke")
        self.assertEqual(
            _location_name_map([self.spoke.location_id]),
            {self.spoke.location_id: "Auga"},
        )

        # Site settings are off and its routes stopped.
        retired = EveLocation.all_objects.get(pk=self.spoke.pk)
        self.assertIsNotNone(retired.deleted)
        self.assertFalse(retired.freight_active)
        self.assertFalse(retired.fleets_active)
        self.assertFalse(retired.market_active)
        self.assertFalse(retired.prices_active)
        route.refresh_from_db()
        self.assertFalse(route.active)
        change = LocationChange.objects.filter(location=retired).first()
        self.assertEqual(change.kind, "retired")
        self.assertEqual(change.details["reason"], "Unanchoring")

    @patch("structures.locations._solar_system_id", return_value=30002538)
    def test_approving_again_restores_the_same_row(self, system):
        # pylint: disable=import-outside-toplevel
        from fleets.models import EveFleet

        self._manager()
        fleet = EveFleet.objects.create(
            start_time="2026-11-01T19:00:00Z",
            description="Old roam",
            type="training",
            status="complete",
            created_by=self.user,
            location=self.spoke,
        )
        self.assertEqual(self._retire(self.spoke.location_id).status_code, 200)

        # A pilot submits it again; it is not "already listed".
        match = svc.find_structure(self.user, "Auga - Old Spoke")
        self.assertNotEqual(match.status, "listed")
        submission = LocationSubmission.objects.create(
            name="Auga - Back Again",
            location_id=self.spoke.location_id,
            short_name="Auga II",
            submitted_by=self.user,
        )
        response = self.client.post(
            f"/api/structures/locations/submissions/{submission.id}/approve",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

        location = EveLocation.objects.get(pk=self.spoke.pk)
        self.assertIsNone(location.deleted)
        self.assertEqual(location.location_name, "Auga - Back Again")
        self.assertEqual(location.short_name, "Auga II")
        # Comes back clean: nothing switched on.
        self.assertFalse(location.freight_active)
        self.assertFalse(location.fleets_active)
        self.assertFalse(location.market_active)
        self.assertEqual(
            EveLocation.all_objects.filter(pk=self.spoke.pk).count(), 1
        )
        self.assertEqual(
            EveFleet.objects.get(pk=fleet.pk).location_id,
            self.spoke.location_id,
        )
        kinds = list(
            LocationChange.objects.filter(location=location).values_list(
                "kind", flat=True
            )
        )
        self.assertIn("retired", kinds)
        self.assertIn("restored", kinds)
        self.assertNotIn("added", kinds)


class FreighterChiefTestCase(TestCase):
    """Freighters chiefs manage structures through their seat."""

    def setUp(self):
        super().setUp()
        self.client = Client()
        tribe = Tribe.objects.create(name="Supply", slug="supply")
        self.group = TribeGroup.objects.create(
            tribe=tribe, name="Freighters", code="supply.freighters"
        )
        # The default wiring a deploy seeds.
        call_command("sync_pilot_features", stdout=StringIO())
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)

    def _seat(self):
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="EU", user=self.user
        )

    def _go_on_leave(self):
        # bulk_create: the save signals would sync Discord roles.
        UserCommunityStatus.objects.bulk_create(
            [
                UserCommunityStatus(
                    user=self.user,
                    status=UserCommunityStatus.STATUS_ON_LEAVE,
                )
            ]
        )

    def _auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def _overview(self):
        return self.client.get(
            "/api/structures/locations/manage/overview", **self._auth()
        )

    def _location(self, **fields):
        return EveLocation.objects.create(
            location_id=1035466617946,
            location_name="Amamake - Police Weapons Facility",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            short_name="Police",
            is_structure=True,
            **fields,
        )

    def _detail(self, location):
        return self.client.get(
            f"/api/structures/locations/{location.location_id}",
            **self._auth(),
        ).json()

    def _patch(self, location, **body):
        return self.client.patch(
            f"/api/structures/locations/{location.location_id}",
            data=json.dumps(body),
            content_type="application/json",
            **self._auth(),
        )

    def _retire(self, location):
        return self.client.post(
            f"/api/structures/locations/{location.location_id}/retire",
            data=json.dumps({"reason": "Unanchoring"}),
            content_type="application/json",
            **self._auth(),
        )

    def _grant(self, codename, app_label):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename=codename, content_type__app_label=app_label
            )
        )

    @patch("structures.locations._solar_system_id", return_value=30002537)
    def test_group_chief_approves_and_turns_freight_on(self, system):
        self._seat()
        submitter = User.objects.create(username="submitter")
        row = LocationSubmission.objects.create(
            location_id=1035466617946,
            name="Amamake - Police Weapons Facility",
            submitted_by=submitter,
        )

        response = self.client.post(
            f"/api/structures/locations/submissions/{row.id}/approve",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.patch(
            "/api/structures/locations/1035466617946",
            data=json.dumps({"freight_active": True}),
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            EveLocation.objects.get(location_id=1035466617946).freight_active
        )

    def test_group_chief_sees_restricted_structures(self):
        self._seat()
        EveLocation.objects.create(
            location_id=1022167642188,
            location_name="Amamake - Hidden",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            short_name="Hidden",
            audience=EveLocation.AUDIENCE_GROUPS,
        )

        response = self.client.get("/api/structures/locations", **self._auth())

        self.assertTrue(response.json()["can_manage"])
        names = [row["short_name"] for row in response.json()["locations"]]
        self.assertIn("Hidden", names)

    def test_tribe_chief_manages(self):
        Tribe.objects.filter(slug="supply").update(chief=self.user)

        self.assertEqual(self._overview().status_code, 200)

    def test_member_cannot_manage(self):
        TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

        self.assertEqual(self._overview().status_code, 403)

    def test_chief_of_another_group_cannot_manage(self):
        other = TribeGroup.objects.create(
            tribe=self.group.tribe, name="Mining", code="supply.mining"
        )
        TribeGroupChief.objects.create(
            tribe_group=other, region="EU", user=self.user
        )

        self.assertEqual(self._overview().status_code, 403)

    def test_chief_of_another_tribe_cannot_manage(self):
        pulse = Tribe.objects.create(name="Pulse", slug="pulse")
        Tribe.objects.filter(pk=pulse.pk).update(chief=self.user)
        group = TribeGroup.objects.create(
            tribe=pulse, name="Thinkspeak", code="pulse.thinkspeak"
        )
        TribeGroupChief.objects.create(
            tribe_group=group, region="EU", user=self.user
        )

        self.assertEqual(self._overview().status_code, 403)

    def test_chief_on_leave_cannot_manage(self):
        self._seat()
        self._go_on_leave()

        self.assertEqual(self._overview().status_code, 403)

    def test_permission_holder_on_leave_keeps_access(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename="change_evelocation",
                content_type__app_label="eveonline",
            )
        )
        self._go_on_leave()

        self.assertEqual(self._overview().status_code, 200)

    def test_chief_gets_the_feature_but_not_market_hubs(self):
        self._seat()

        features = get_user_feature_codes(self.user)

        self.assertIn("structures.locations.manage", features)
        self.assertNotIn("market.manage", features)
        self.assertNotIn(
            "eveonline.change_evelocation",
            get_user_permissions(self.user.id),
        )
        self.assertFalse(can_use_feature(self.user, "market.manage"))

    def test_chief_cannot_add_a_market_hub(self):
        self._seat()
        location = self._location()

        response = self._patch(
            location, market_active=True, prices_active=True
        )

        self.assertEqual(response.status_code, 403)
        location.refresh_from_db()
        self.assertFalse(location.market_active)
        self.assertFalse(location.prices_active)

    def test_chief_cannot_switch_price_tracking_off(self):
        self._seat()
        location = self._location(market_active=True, prices_active=True)

        response = self._patch(
            location, prices_active=False, description="Dock here"
        )

        self.assertEqual(response.status_code, 403)
        location.refresh_from_db()
        self.assertTrue(location.prices_active)
        # Nothing else in a refused change is saved.
        self.assertEqual(location.description, "")

    def test_chief_edits_a_market_hub_leaving_its_switches(self):
        self._seat()
        location = self._location(market_active=True, prices_active=True)

        response = self._patch(
            location,
            market_active=True,
            prices_active=True,
            description="Dock here",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["can_manage_market"])

    def test_chief_cannot_retire_a_market_hub(self):
        self._seat()
        location = self._location(prices_active=True)

        self.assertEqual(self._retire(location).status_code, 403)
        self.assertFalse(self._overview().json()["can_manage_market"])

        location.refresh_from_db()
        self.assertTrue(location.prices_active)
        self.assertTrue(EveLocation.objects.filter(pk=location.pk).exists())

    def test_chief_retires_a_structure_without_a_market(self):
        self._seat()
        location = self._location(freight_active=True)

        self.assertEqual(self._retire(location).status_code, 200)

    def test_chief_in_the_market_group_changes_market_hubs(self):
        self._seat()
        market = TribeGroup.objects.create(
            tribe=self.group.tribe, name="Market", code="supply.market"
        )
        call_command("sync_pilot_features", stdout=StringIO())
        clear_feature_cache()
        TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=market,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        location = self._location()

        response = self._patch(location, market_active=True)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["can_manage_market"])

    def test_chief_cannot_see_or_change_the_campaign_link(self):
        # pylint: disable=import-outside-toplevel
        from campaigns.tests.helpers import make_campaign

        self._seat()
        campaign = make_campaign()
        location = self._location(deployment_campaign=campaign)

        detail = self._detail(location)
        self.assertTrue(detail["can_manage"])
        self.assertFalse(detail["can_link_campaign"])
        self.assertIsNone(detail["deployment_campaign"])

        real = self._patch(location, deployment_campaign_id=campaign.id)
        made_up = self._patch(location, deployment_campaign_id=999999)
        clear = self._patch(location, clear_deployment_campaign=True)

        self.assertEqual(
            [r.status_code for r in (real, made_up, clear)], [403, 403, 403]
        )
        # A real campaign and a made-up one answer alike.
        self.assertEqual(real.json(), made_up.json())
        location.refresh_from_db()
        self.assertEqual(location.deployment_campaign_id, campaign.id)

    def test_history_names_the_campaign_only_to_those_who_may_link_it(self):
        # pylint: disable=import-outside-toplevel
        from campaigns.tests.helpers import make_campaign

        campaign = make_campaign()
        location = self._location(audience=EveLocation.AUDIENCE_PUBLIC)
        self._grant("change_evelocation", "eveonline")
        linked = self._patch(location, deployment_campaign_id=campaign.id)

        def summaries(response):
            return [change["summary"] for change in response["changes"]]

        named = f"linked the deployment to {campaign.name}"
        self.assertIn(named, summaries(linked.json()))

        self.user.user_permissions.clear()
        self._seat()
        signed_out = self.client.get(
            f"/api/structures/locations/{location.location_id}"
        ).json()
        for detail in (self._detail(location), signed_out):
            self.assertIn(
                "linked the deployment to a campaign", summaries(detail)
            )
            self.assertNotIn(campaign.name, json.dumps(detail["changes"]))

    def test_chief_with_campaign_management_links_a_campaign(self):
        # pylint: disable=import-outside-toplevel
        from campaigns.tests.helpers import make_campaign

        self._seat()
        self._grant("change_campaign", "campaigns")
        campaign = make_campaign()
        location = self._location()

        response = self._patch(location, deployment_campaign_id=campaign.id)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["deployment_campaign"]["id"], campaign.id
        )

    def test_permission_holder_keeps_market_and_campaign_rights(self):
        self._grant("change_evelocation", "eveonline")
        location = self._location()

        detail = self._detail(location)

        self.assertTrue(detail["can_manage_market"])
        self.assertTrue(detail["can_link_campaign"])
        self.assertEqual(
            self._patch(location, market_active=True).status_code, 200
        )

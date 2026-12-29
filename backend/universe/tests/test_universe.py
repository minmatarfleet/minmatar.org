"""Universe: structure visibility, reports, the global timerboard and moons."""

import json
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser, Group, User
from django.core.cache import cache
from django.db import connection
from django.db.models import signals
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import EveConstellation, EveRegion, EveSolarSystem

from app.test import TestCase
from app.testing import make_token
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from groups.models import AffiliationType, UserAffiliation
from intel.models import IntelAffiliation, IntelBloc, IntelEntity
from moons.metenox import METENOX_TYPE_ID
from moons.models import (
    EveMoon,
    EveMoonDistribution,
    EveMoonScan,
    MetenoxKill,
)
from moons.parser import _store_scan
from moons.test_net_profit import PRICES
from structures.models import EveStructure, EveStructureTimer
from structures.reported import (
    ReportDetails,
    _active_metenox_on_moon,
    absorb_reported_structure,
    candidates,
    match_structure,
    normalise_name,
    record_report,
)
from universe.access import (
    can_change_visibility,
    can_see_moon_contents,
    can_see_structure,
    visible_structures,
)

ALLOW = "universe.router.can_use_feature"
ESI = "eveonline.client.EsiClient"

AMAMAKE = 30002537
TU_O0T = 30001111


def _system(system_id, name):
    region, _ = EveRegion.objects.get_or_create(
        id=10000030, defaults={"name": "Heimatar"}
    )
    constellation, _ = EveConstellation.objects.get_or_create(
        id=20000334,
        defaults={
            "name": "Anher",
            "eve_region": region,
            "position_x": 0.0,
            "position_y": 0.0,
            "position_z": 0.0,
        },
    )
    return EveSolarSystem.objects.get_or_create(
        id=system_id,
        defaults={
            "name": name,
            "eve_constellation": constellation,
            "security_status": 0.4,
            "position_x": 0.0,
            "position_y": 0.0,
            "position_z": 0.0,
            "enabled_sections": 0,
        },
    )[0]


class UniverseFixture(TestCase):
    """Two alliance corporations and one outside, with a pilot for each
    role the visibility rules care about."""

    def setUp(self):
        super().setUp()
        # Creating groups and affiliations would call Discord, as in
        # groups.tests.test_feature_access.
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        self.client = Client()
        _system(AMAMAKE, "Amamake")
        _system(TU_O0T, "TU-O0T")
        alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            name="Minmatar Fleet Alliance",
        )
        self.corp = EveCorporation.objects.create(
            corporation_id=2001, name="Rattini Tribe", alliance=alliance
        )
        self.sibling = EveCorporation.objects.create(
            corporation_id=2002, name="Soltech Armada", alliance=alliance
        )
        group = Group.objects.create(name="Alliance")
        self.alliance_affiliation = AffiliationType.objects.create(
            name="Alliance", group=group, priority=10
        )
        self.associate_affiliation = AffiliationType.objects.create(
            name="Associate",
            group=Group.objects.create(name="Associate"),
            priority=8,
        )
        self.militia_affiliation = AffiliationType.objects.create(
            name="Militia",
            group=Group.objects.create(name="Militia"),
            priority=5,
        )
        self.pilots = {
            "superuser": self._pilot("superuser", superuser=True),
            "director": self._pilot("director", corp=self.corp, director=True),
            "steward": self._pilot("steward", corp=self.corp, steward=True),
            "alt_director": self._pilot("alt_director", corp=self.sibling),
            "member": self._pilot("member", corp=self.corp),
            "sibling_member": self._pilot("sibling_member", corp=self.sibling),
            "sibling_steward": self._pilot(
                "sibling_steward", corp=self.sibling, steward_of=self.sibling
            ),
            "outsider": self._pilot("outsider", corp=None, alliance=False),
            # A BUILD-style partner corporation outside the alliance.
            "associate": self._pilot(
                "associate", affiliation=self.associate_affiliation
            ),
            "militia": self._pilot(
                "militia", affiliation=self.militia_affiliation
            ),
        }
        # The alt director's main is in the sibling corp; an alt is a
        # director of Rattini Tribe.
        alt = EveCharacter.objects.create(
            character_id=9001,
            character_name="Alt",
            corporation_id=self.corp.corporation_id,
            user=self.pilots["alt_director"],
        )
        self.corp.directors.add(alt)
        self.structures = {
            visibility: self._esi_structure(index, visibility)
            for index, visibility in enumerate(
                ["alliance", "corporation", "private"], start=1
            )
        }
        self.reported = EveStructure.objects.create(
            id=EveStructure.REPORTED_ID_BASE,
            system_id=TU_O0T,
            system_name="TU-O0T",
            type_id=35832,
            type_name="Astrahus",
            name="Cerulean Cave",
            owner_corporation_name="Veritas Holdings",
            visibility="alliance",
            source="reported",
        )

    _next_character = 100

    def _pilot(
        self,
        name,
        corp=None,
        superuser=False,
        director=False,
        steward=False,
        steward_of=None,
        alliance=True,
        affiliation=None,
    ):
        user = User.objects.create(username=name, is_superuser=superuser)
        if affiliation is None and alliance:
            affiliation = self.alliance_affiliation
        if affiliation is not None:
            UserAffiliation.objects.create(user=user, affiliation=affiliation)
        UniverseFixture._next_character += 1
        character = EveCharacter.objects.create(
            character_id=UniverseFixture._next_character,
            character_name=name.title(),
            corporation_id=corp.corporation_id if corp else 3999,
            user=user,
        )
        if director:
            corp.directors.add(character)
        if steward:
            corp.stewards.add(character)
        if steward_of:
            steward_of.stewards.add(character)
        return user

    def _esi_structure(self, index, visibility):
        return EveStructure.objects.create(
            id=1000 + index,
            system_id=AMAMAKE,
            system_name="Amamake",
            type_id=35833,
            type_name="Fortizar",
            name=f"Amamake - {visibility}",
            reinforce_hour=19,
            corporation=self.corp,
            visibility=visibility,
        )

    def get(self, user, url):
        return self.client.get(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
        )

    def send(self, user, method, url, payload):
        return getattr(self.client, method)(
            url,
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )


# Who sees which structure. Reported rows are always alliance-wide.
MATRIX = {
    "superuser": {"alliance", "corporation", "private", "reported"},
    "director": {"alliance", "corporation", "private", "reported"},
    "steward": {"alliance", "corporation", "private", "reported"},
    "alt_director": {"alliance", "corporation", "private", "reported"},
    "member": {"alliance", "corporation", "reported"},
    "sibling_member": {"alliance", "reported"},
    "sibling_steward": {"alliance", "reported"},
    "associate": {"alliance", "reported"},
    "militia": set(),
    "outsider": set(),
}


class VisibilityTests(UniverseFixture):
    def _rows(self):
        return {**self.structures, "reported": self.reported}

    def test_visibility_matrix(self):
        for pilot, expected in MATRIX.items():
            user = self.pilots[pilot]
            for key, structure in self._rows().items():
                with self.subTest(pilot=pilot, structure=key):
                    self.assertEqual(
                        can_see_structure(user, structure), key in expected
                    )

    def test_queryset_matches_row_check(self):
        for pilot, user in self.pilots.items():
            visible = set(
                visible_structures(user).values_list("id", flat=True)
            )
            for key, structure in self._rows().items():
                with self.subTest(pilot=pilot, structure=key):
                    self.assertEqual(
                        structure.id in visible,
                        can_see_structure(user, structure),
                    )

    def test_anonymous_sees_nothing(self):
        self.assertEqual(visible_structures(AnonymousUser()).count(), 0)

    def test_only_owning_managers_change_visibility(self):
        private = self.structures["private"]
        self.assertTrue(
            can_change_visibility(self.pilots["director"], private)
        )
        self.assertTrue(can_change_visibility(self.pilots["steward"], private))
        self.assertTrue(
            can_change_visibility(self.pilots["alt_director"], private)
        )
        self.assertTrue(
            can_change_visibility(self.pilots["superuser"], private)
        )
        self.assertFalse(can_change_visibility(self.pilots["member"], private))
        self.assertFalse(
            can_change_visibility(self.pilots["sibling_steward"], private)
        )
        # Reported structures stay alliance-wide.
        self.assertFalse(
            can_change_visibility(self.pilots["superuser"], self.reported)
        )


@patch(ALLOW, return_value=True)
class StructureApiTests(UniverseFixture):
    def test_list_returns_only_visible(self, _):
        response = self.get(self.pilots["member"], "/api/universe/structures")
        self.assertEqual(response.status_code, 200)
        names = {row["name"] for row in response.json()["structures"]}
        self.assertEqual(
            names,
            {"Amamake - alliance", "Amamake - corporation", "Cerulean Cave"},
        )

    def test_associate_lists_alliance_wide_structures(self, _):
        response = self.get(
            self.pilots["associate"], "/api/universe/structures"
        )
        self.assertEqual(response.status_code, 200)
        names = {row["name"] for row in response.json()["structures"]}
        self.assertEqual(names, {"Amamake - alliance", "Cerulean Cave"})

    def test_hidden_structure_is_404(self, _):
        private = self.structures["private"]
        response = self.get(
            self.pilots["member"], f"/api/universe/structures/{private.id}"
        )
        self.assertEqual(response.status_code, 404)

    def test_manager_changes_visibility(self, _):
        private = self.structures["private"]
        response = self.send(
            self.pilots["steward"],
            "patch",
            f"/api/universe/structures/{private.id}/visibility",
            {"visibility": "alliance"},
        )
        self.assertEqual(response.status_code, 200)
        private.refresh_from_db()
        self.assertEqual(private.visibility, "alliance")

    def test_member_cannot_change_visibility(self, _):
        corp_only = self.structures["corporation"]
        response = self.send(
            self.pilots["member"],
            "patch",
            f"/api/universe/structures/{corp_only.id}/visibility",
            {"visibility": "alliance"},
        )
        self.assertEqual(response.status_code, 403)

    def test_hidden_visibility_change_is_404(self, _):
        private = self.structures["private"]
        response = self.send(
            self.pilots["sibling_steward"],
            "patch",
            f"/api/universe/structures/{private.id}/visibility",
            {"visibility": "alliance"},
        )
        self.assertEqual(response.status_code, 404)

    def test_match_offers_only_visible_candidates(self, _):
        response = self.send(
            self.pilots["member"],
            "post",
            "/api/universe/structures/match",
            {"system_name": "Amamake", "type_id": 35833, "name": ""},
        )
        names = {row["name"] for row in response.json()["candidates"]}
        self.assertNotIn("Amamake - private", names)
        self.assertIn("Amamake - corporation", names)

    def test_report_on_hidden_row_updates_it_silently(self, _):
        private = self.structures["private"]
        private.fitting = None
        private.save()
        response = self.send(
            self.pilots["sibling_member"],
            "post",
            "/api/universe/structures/report",
            {
                "system_name": "Amamake",
                "type_id": 35833,
                "name": "Amamake - private",
                "fitting": "Standup Market Hub I",
            },
        )
        self.assertEqual(response.json(), {"status": "recorded"})
        private.refresh_from_db()
        self.assertEqual(private.fitting, "Standup Market Hub I")
        self.assertEqual(private.visibility, "private")
        self.assertEqual(private.source, "esi")
        self.assertEqual(
            EveStructure.objects.filter(source="reported").count(), 1
        )

    def test_new_report_gets_a_reported_id(self, _):
        response = self.send(
            self.pilots["member"],
            "post",
            "/api/universe/structures/report",
            {
                "system_name": "TU-O0T",
                "type_id": 35833,
                "name": "TU-O0T - Forward Post",
                "corporation_name": "Rattini Tribe",
                "reinforce_hour": 3,
            },
        )
        self.assertEqual(response.status_code, 200)
        row = EveStructure.objects.get(name="TU-O0T - Forward Post")
        self.assertLess(row.id, EveStructure.REPORTED_ID_BASE)
        self.assertEqual(row.visibility, "alliance")
        self.assertEqual(row.corporation, self.corp)
        self.assertIsNone(row.esi_structure_id)

    def test_cyno_beacon_and_jammer_are_reportable(self, _):
        for type_id, name in (
            (35840, "Upwell Cyno Beacon - Pharolux Cyno Beacon"),
            (37534, "Tenebrex Cyno Jammer"),
        ):
            response = self.send(
                self.pilots["member"],
                "post",
                "/api/universe/structures/report",
                {"system_name": "TU-O0T", "type_id": type_id, "name": name},
            )
            self.assertEqual(response.status_code, 200, response.content)
            self.assertTrue(
                EveStructure.objects.filter(type_id=type_id).exists()
            )

    def test_jump_gate_in_an_unloaded_system_is_found_through_esi(self, _):
        """Most of null-sec is not in the local universe table until
        something loads it; a jump gate there must still be reportable."""
        gate = {
            "system_name": "1DQ1-A",
            "type_id": 35841,
            "name": "1DQ1-A \u00bb 8WA-Z6 - Highway",
        }

        def load(id):  # pylint: disable=redefined-builtin
            return _system(id, "1DQ1-A"), True

        with patch(ESI) as esi, patch(
            "eveuniverse.models.EveSolarSystem.objects.get_or_create_esi",
            side_effect=load,
        ):
            esi.return_value.resolve_universe_ids.return_value.success.return_value = (
                True
            )
            esi.return_value.resolve_universe_ids.return_value.results.return_value = {
                "systems": [{"id": 30004759, "name": "1DQ1-A"}]
            }
            match = self.send(
                self.pilots["member"],
                "post",
                "/api/universe/structures/match",
                gate,
            )
            self.assertTrue(match.json()["system_found"])
            report = self.send(
                self.pilots["member"],
                "post",
                "/api/universe/structures/report",
                gate,
            )
        self.assertEqual(report.status_code, 200, report.content)
        row = EveStructure.objects.get(type_id=35841)
        self.assertEqual((row.system_id, row.name), (30004759, gate["name"]))

    def test_report_takes_the_alliance_from_the_corporation(self, _):
        hostile = EveAlliance.objects.create(
            alliance_id=99010022, name="Scary Wormhole People"
        )
        EveCorporation.objects.create(
            corporation_id=1705300610, name="TDSIN", alliance=hostile
        )
        response = self.send(
            self.pilots["member"],
            "post",
            "/api/universe/structures/report",
            {
                "system_name": "TU-O0T",
                "type_id": 35832,
                "name": "TU-O0T - Hole",
                "corporation_name": "TDSIN",
            },
        )
        self.assertEqual(response.status_code, 200)
        row = EveStructure.objects.get(name="TU-O0T - Hole")
        self.assertEqual(row.owner_alliance_name, "Scary Wormhole People")

    def test_report_asks_esi_for_an_unknown_corporations_alliance(self, _):
        with patch(ESI) as esi:
            client = esi.return_value
            client.resolve_universe_ids.return_value.success.return_value = (
                True
            )
            client.resolve_universe_ids.return_value.results.return_value = {
                "corporations": [{"id": 98000001, "name": "Far Away Corp"}]
            }
            client.get_corporation.return_value.success.return_value = True
            client.get_corporation.return_value.results.return_value = {
                "alliance_id": 99000001
            }
            client.get_alliance.return_value.success.return_value = True
            client.get_alliance.return_value.results.return_value = {
                "name": "Far Away Alliance"
            }
            self.send(
                self.pilots["member"],
                "post",
                "/api/universe/structures/report",
                {
                    "system_name": "TU-O0T",
                    "type_id": 35832,
                    "name": "TU-O0T - Far",
                    "corporation_name": "Far Away Corp",
                },
            )
        row = EveStructure.objects.get(name="TU-O0T - Far")
        self.assertEqual(row.owner_alliance_name, "Far Away Alliance")
        self.assertEqual(row.owner_corporation_name, "Far Away Corp")

    def test_affiliation_comes_from_the_owners_bloc(self, _):
        cache.clear()
        snuffed = IntelEntity.objects.create(
            kind="alliance", eve_id=99004901, name="Snuffed Out"
        )
        bloc = IntelBloc.objects.create(
            name="Snuffed Out", anchor=snuffed, manual=True
        )
        pet = IntelEntity.objects.create(
            kind="alliance", eve_id=99010022, name="Scary Wormhole People"
        )
        IntelAffiliation.objects.create(
            entity=pet,
            bloc=bloc,
            relation="pet",
            status="confirmed",
            confidence=0.9,
        )
        EveAlliance.objects.create(
            alliance_id=99010022, name="Scary Wormhole People"
        )
        self.reported.owner_alliance_name = "Scary Wormhole People"
        self.reported.affiliated_alliance_name = "typed by hand"
        self.reported.save()
        response = self.get(
            self.pilots["member"],
            f"/api/universe/structures/{self.reported.id}",
        )
        self.assertEqual(
            response.json()["affiliated_alliance_name"], "Snuffed Out"
        )

    def test_report_with_unknown_system_is_400(self, _):
        response = self.send(
            self.pilots["member"],
            "post",
            "/api/universe/structures/report",
            {"system_name": "Nowhere", "type_id": 35833},
        )
        self.assertEqual(response.status_code, 400)

    def test_confirm_marks_last_seen(self, _):
        response = self.send(
            self.pilots["member"],
            "post",
            f"/api/universe/structures/{self.reported.id}/confirm",
            {},
        )
        self.assertEqual(response.status_code, 200)
        self.reported.refresh_from_db()
        self.assertEqual(
            self.reported.last_confirmed_by, self.pilots["member"]
        )


class ReportRulesTests(UniverseFixture):
    def test_normalise_name_strips_system_prefix(self):
        self.assertEqual(
            normalise_name("  TU-O0T -  Cerulean   Cave ", "TU-O0T"),
            "cerulean cave",
        )

    def test_report_never_overwrites_esi_fields(self):
        alliance_row = self.structures["alliance"]
        record_report(
            self.pilots["member"],
            ReportDetails(
                system_name="Amamake",
                type_id=35833,
                name="Something else",
                reinforce_hour=4,
            ),
            alliance_row,
            visible_structures(self.pilots["member"]),
        )
        alliance_row.refresh_from_db()
        self.assertEqual(alliance_row.name, "Amamake - alliance")
        self.assertEqual(alliance_row.reinforce_hour, 19)

    def test_resubmit_corrects_reported_type(self):
        row = record_report(
            self.pilots["member"],
            ReportDetails(
                system_name="TU-O0T", type_id=35833, name="Cerulean Cave"
            ),
            self.reported,
            visible_structures(self.pilots["member"]),
        )
        row.refresh_from_db()
        self.assertEqual(row.id, self.reported.id)
        self.assertEqual(row.type_id, 35833)
        self.assertEqual(row.type_name, "Fortizar")
        self.assertEqual(row.name, "Cerulean Cave")

    def test_resubmit_renames_unnamed_reported_row(self):
        unnamed = EveStructure.objects.create(
            id=EveStructure.REPORTED_ID_BASE - 1,
            system_id=TU_O0T,
            system_name="TU-O0T",
            type_id=35832,
            type_name="Astrahus",
            name="TU-O0T - Astrahus",
            visibility="alliance",
            source="reported",
        )
        offered = candidates(
            EveStructure.objects.filter(system_id=TU_O0T),
            35826,
            "",
            "TU-O0T",
        )
        self.assertIn(unnamed, offered)
        self.assertNotIn(self.reported, offered)
        record_report(
            self.pilots["member"],
            ReportDetails(system_name="TU-O0T", type_id=35826),
            unnamed,
            visible_structures(self.pilots["member"]),
        )
        unnamed.refresh_from_db()
        self.assertEqual(unnamed.type_id, 35826)
        self.assertEqual(unnamed.type_name, "Azbel")
        self.assertEqual(unnamed.name, "TU-O0T - Azbel")

    def test_report_never_changes_esi_type(self):
        alliance_row = self.structures["alliance"]
        type_id = alliance_row.type_id
        record_report(
            self.pilots["member"],
            ReportDetails(system_name="Amamake", type_id=35826),
            alliance_row,
            visible_structures(self.pilots["member"]),
        )
        alliance_row.refresh_from_db()
        self.assertEqual(alliance_row.type_id, type_id)

    def test_ambiguous_hidden_match_is_flagged(self):
        for index in (7, 8):
            EveStructure.objects.create(
                id=2000 + index,
                system_id=TU_O0T,
                system_name="TU-O0T",
                type_id=35825,
                type_name="Raitaru",
                name=f"Hidden {index}",
                corporation=self.corp,
                visibility="private",
            )
        row = record_report(
            self.pilots["sibling_member"],
            ReportDetails(system_name="TU-O0T", type_id=35825),
            None,
            visible_structures(self.pilots["sibling_member"]),
        )
        self.assertTrue(row.possible_duplicate)
        self.assertEqual(row.source, "reported")

    def test_esi_sync_absorbs_reported_row(self):
        timer = EveStructureTimer.objects.create(
            name="Cerulean Cave",
            state="armor",
            type="astrahus",
            timer=timezone.now() + timedelta(hours=5),
            system_name="TU-O0T",
            structure=self.reported,
        )
        esi = EveStructure.objects.create(
            id=1050000000001,
            system_id=TU_O0T,
            system_name="TU-O0T",
            type_id=35832,
            type_name="Astrahus",
            name="TU-O0T - Cerulean Cave",
            reinforce_hour=3,
            corporation=self.corp,
        )
        self.assertEqual(absorb_reported_structure(esi), 1)
        timer.refresh_from_db()
        esi.refresh_from_db()
        self.assertEqual(timer.structure_id, esi.id)
        self.assertEqual(esi.visibility, "alliance")
        self.assertFalse(
            EveStructure.objects.filter(id=self.reported.id).exists()
        )

    def test_faction_fortizar_is_reportable_by_its_own_name(self):
        row = record_report(
            self.pilots["member"],
            ReportDetails(system_name="TU-O0T", type_id=47513),
            None,
            visible_structures(self.pilots["member"]),
        )
        self.assertEqual(row.type_id, 47513)
        self.assertEqual(row.type_name, "'Draccous' Fortizar")
        self.assertEqual(row.name, "TU-O0T - 'Draccous' Fortizar")

    def test_faction_variant_matches_its_plain_hull(self):
        """A pilot who reported a 'Draccous' Fortizar as a plain Fortizar
        still described it: a report of the faction type finds that row."""
        plain = EveStructure.objects.create(
            id=EveStructure.REPORTED_ID_BASE - 1,
            system_id=TU_O0T,
            system_name="TU-O0T",
            type_id=35833,
            type_name="Fortizar",
            name="Crossing the Rubicon",
            visibility="alliance",
            source="reported",
        )
        rows = EveStructure.objects.filter(system_id=TU_O0T)
        self.assertEqual(candidates(rows, 47513, "", "TU-O0T")[0], plain)
        self.assertEqual(
            match_structure(rows, 47513, "", "TU-O0T").structure, plain
        )
        self.assertIsNone(match_structure(rows, 35834, "", "TU-O0T").structure)

    def test_two_faction_variants_are_different_structures(self):
        moreau = EveStructure.objects.create(
            id=EveStructure.REPORTED_ID_BASE - 1,
            system_id=TU_O0T,
            system_name="TU-O0T",
            type_id=47512,
            type_name="'Moreau' Fortizar",
            name="TU-O0T - 'Moreau' Fortizar",
            visibility="alliance",
            source="reported",
        )
        rows = EveStructure.objects.filter(id=moreau.id)
        self.assertIsNone(match_structure(rows, 47513, "", "TU-O0T").structure)
        self.assertEqual(
            match_structure(rows, 35833, "", "TU-O0T").structure, moreau
        )


@patch(ALLOW, return_value=True)
class TimerApiTests(UniverseFixture):
    def test_timers_hide_private_structures(self, _):
        now = timezone.now()
        EveStructureTimer.objects.create(
            name="Private",
            state="armor",
            type="fortizar",
            timer=now + timedelta(hours=2),
            system_name="Amamake",
            structure=self.structures["private"],
        )
        EveStructureTimer.objects.create(
            name="Cerulean Cave",
            state="hull",
            type="astrahus",
            timer=now + timedelta(hours=1),
            system_name="TU-O0T",
        )
        EveStructureTimer.objects.create(
            name="Old",
            state="hull",
            type="astrahus",
            timer=now - timedelta(days=30),
            system_name="TU-O0T",
        )
        response = self.get(self.pilots["member"], "/api/universe/timers")
        names = [row["name"] for row in response.json()["timers"]]
        self.assertEqual(names, ["Cerulean Cave"])
        self.assertTrue(response.json()["timers"][0]["final"])

    def _timer(self, name, state="armor", kind="astrahus", **fields):
        at = timezone.now() + fields.pop("ago", timedelta())
        return EveStructureTimer.objects.create(
            name=name,
            state=state,
            type=kind,
            timer=at,
            system_name="TU-O0T",
            **fields,
        )

    def _board(self):
        response = self.get(self.pilots["member"], "/api/universe/timers")
        return response.json()["timers"]

    def test_a_timer_is_active_until_the_structure_repairs(self, _):
        """An armor timer repairs after 15 minutes, a hull timer after 30."""
        minute = timedelta(minutes=1)
        self._timer("Later", ago=60 * minute)
        self._timer("Repaired", ago=-16 * minute)
        self._timer("Hull, out first", state="hull", ago=-14 * minute)
        self._timer("Armor, repairs first", ago=-10 * minute)
        self._timer("Gone", state="unanchoring", ago=-minute)
        rows = self._board()
        self.assertEqual(
            [(row["name"], row["done"]) for row in rows],
            [
                ("Armor, repairs first", False),
                ("Hull, out first", False),
                ("Later", False),
                ("Gone", True),
                ("Repaired", True),
            ],
        )
        armor = rows[0]
        self.assertEqual(
            datetime.fromisoformat(armor["repair_ends"])
            - datetime.fromisoformat(armor["at"]),
            timedelta(minutes=15),
        )

    def test_a_row_knows_its_owner_by_the_names_on_the_timer(self, _):
        IntelEntity.objects.create(
            kind="alliance", eve_id=1988009451, name="Curatores Veritatis"
        )
        IntelEntity.objects.create(
            kind="corporation", eve_id=98785346, name="Prime Directive."
        )
        ours = EveAlliance.objects.get_or_create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            defaults={"name": "Minmatar Fleet Alliance"},
        )[0]
        EveCorporation.objects.create(
            corporation_id=98000777, name="Our Builders", alliance=ours
        )
        hour = timedelta(hours=1)
        self._timer("a", ago=hour, alliance_name=" Curatores Veritatis ")
        self._timer("b", ago=2 * hour, corporation_name="Prime Directive.")
        self._timer("c", ago=3 * hour, corporation_name="Our Builders")
        self._timer("d", ago=4 * hour, corporation_name="Who Knows")
        self._timer(
            "e",
            ago=5 * hour,
            corporation_name="Our Builders",
            alliance_name="FL33T",
        )
        self._timer("f", ago=6 * hour)
        self.assertEqual(
            [
                (row["alliance_id"], row["corporation_id"], row["ours"])
                for row in self._board()
            ],
            [
                (1988009451, None, False),
                (None, 98785346, False),
                (MINMATAR_FLEET_ALLIANCE_ID, 98000777, True),
                (None, None, False),
                (None, 98000777, True),
                (None, None, False),
            ],
        )

    def test_owners_take_the_same_queries_however_many_timers(self, _):
        self._timer("One", corporation_name="One", alliance_name="A")
        with CaptureQueriesContext(connection) as one:
            self._board()
        for number in range(5):
            self._timer(str(number), corporation_name=str(number))
        with CaptureQueriesContext(connection) as many:
            self._board()
        self.assertEqual(len(many), len(one))


@patch(ALLOW, return_value=True)
class MoonApiTests(UniverseFixture):
    def setUp(self):
        super().setUp()
        self.moon = EveMoon.objects.create(
            system="Amamake",
            planet="VII",
            moon=1,
            monthly_revenue=3_000_000_000,
        )
        EveMoonDistribution.objects.create(
            moon=self.moon, ore="Xenotime", yield_percent=0.31
        )
        EveMoonScan.objects.create(moon=self.moon, raw_text="Xenotime\t0.31")

    def test_pilot_gets_null_contents(self, _):
        response = self.get(self.pilots["member"], "/api/universe/moons")
        body = response.json()
        self.assertFalse(body["can_view_contents"])
        moon = body["moons"][0]
        self.assertIsNone(moon["monthly_revenue"])
        self.assertIsNone(moon["ores"])
        self.assertIsNone(moon["rarity"])

    def test_structure_manager_sees_contents(self, _):
        response = self.get(self.pilots["director"], "/api/universe/moons")
        moon = response.json()["moons"][0]
        self.assertEqual(moon["rarity"], 64)
        self.assertEqual(moon["monthly_revenue"], 3_000_000_000)
        self.assertEqual(len(moon["scans"]), 1)

    def _moon(self, system, number, ore, revenue):
        moon = EveMoon.objects.create(
            system=system, planet="I", moon=number, monthly_revenue=revenue
        )
        EveMoonDistribution.objects.create(
            moon=moon, ore=ore, yield_percent=0.2
        )
        return moon

    def test_moons_come_a_page_at_a_time(self, _):
        for n in range(1, 6):
            self._moon("Teonusude", n, "Cinnabar", n * 1_000_000)
        url = "/api/universe/moons?page_size=2&page=2"
        body = self.get(self.pilots["director"], url).json()
        self.assertEqual(body["total"], 6)
        self.assertEqual(body["page"], 2)
        self.assertEqual(body["page_size"], 2)
        # Revenue order: Amamake (3b), then Teonusude 5, 4, 3, ...
        self.assertEqual([m["moon"] for m in body["moons"]], [4, 3])

    def test_a_moon_page_past_the_end_is_empty(self, _):
        director = self.pilots["director"]
        for page in (10**9, 2**70):
            response = self.get(director, f"/api/universe/moons?page={page}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["moons"], [])
            self.assertEqual(response.json()["total"], 1)

    def test_moon_search_takes_digits_that_are_not_moon_numbers(self, _):
        director = self.pilots["director"]
        for token in ("²", "9" * 30):
            response = self.get(director, f"/api/universe/moons?q={token}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["total"], 0)

    def test_moons_search_and_rarity_filter(self, _):
        self._moon("Teonusude", 1, "Cinnabar", 1)
        self._moon("Teonusude", 2, "Bitumens", 1)
        director = self.pilots["director"]
        body = self.get(director, "/api/universe/moons?q=teon").json()
        self.assertEqual(body["total"], 2)
        counts = {c["rarity"]: c["count"] for c in body["rarity_counts"]}
        self.assertEqual(counts, {0: 2, 64: 0, 32: 1, 16: 0})
        body = self.get(director, "/api/universe/moons?rarity=64").json()
        self.assertEqual([m["system"] for m in body["moons"]], ["Amamake"])
        body = self.get(director, "/api/universe/moons?q=cinnabar").json()
        self.assertEqual([m["moon"] for m in body["moons"]], [1])

    def test_pilot_cannot_search_or_filter_by_contents(self, _):
        self._moon("Teonusude", 1, "Cinnabar", 1)
        member = self.pilots["member"]
        body = self.get(member, "/api/universe/moons?q=xenotime").json()
        self.assertEqual(body["total"], 0)
        body = self.get(member, "/api/universe/moons?rarity=64").json()
        self.assertEqual(body["total"], 2)
        self.assertEqual(body["rarity_counts"], [])

    @patch("universe.router.get_prices", return_value=PRICES)
    def test_member_sees_own_scan_not_other_moons(self, unused_prices, _):
        member = self.pilots["member"]
        other = self.pilots["sibling_member"]
        scan = EveMoonScan.objects.get(moon=self.moon)
        scan.reported_by = member
        scan.save(update_fields=["reported_by"])
        self.moon.monthly_net = 2_600_000_000
        self.moon.monthly_revenue = 9_999_999_999
        self.moon.profit = {
            "output": [
                {
                    "name": "Xenotime",
                    "units": 1,
                    "price": 1.0,
                    "isk": 9_999_999_999,
                }
            ],
            "fuel": [],
            "priced_at": None,
        }
        self.moon.save()
        stripped = EveMoon.objects.create(
            system="Teonusude",
            planet="I",
            moon=9,
            monthly_revenue=500_000_000,
        )
        EveMoonDistribution.objects.create(
            moon=stripped, ore="Cinnabar", yield_percent=0.2
        )
        EveMoonScan.objects.create(
            moon=stripped,
            raw_text="Cinnabar\t0.2",
            reported_by=other,
        )
        body = self.get(member, "/api/universe/moons").json()
        self.assertFalse(body["can_view_contents"])
        by_moon = {row["moon"]: row for row in body["moons"]}
        own = by_moon[1]
        self.assertEqual(own["rarity"], 64)
        self.assertNotEqual(own["monthly_revenue"], 9_999_999_999)
        self.assertNotEqual(own["monthly_net"], 2_600_000_000)
        # PRICES has no Xenotime products, so ISK is omitted rather than
        # falling back to the stored manager scan.
        self.assertIsNone(own["profit"])
        self.assertIsNone(own["monthly_revenue"])
        self.assertEqual(len(own["ores"]), 1)
        self.assertEqual(own["ores"][0]["ore"], "Xenotime")
        self.assertEqual(len(own["scans"]), 1)
        self.assertFalse(own["has_drill"])
        self.assertFalse(own["has_current_drill"])
        self.assertIsNone(own["metenox_kills"])
        other_row = by_moon[9]
        self.assertIsNone(other_row["ores"])
        self.assertIsNone(other_row["rarity"])

    def test_add_moon_without_scan_hides_contents(self, _):
        member = self.pilots["member"]
        moon = EveMoon.objects.create(
            system="Amamake",
            planet="VIII",
            moon=3,
            reported_by=member,
        )
        body = self.get(member, "/api/universe/moons?q=VIII").json()
        row = body["moons"][0]
        self.assertEqual(row["id"], moon.id)
        self.assertIsNone(row["ores"])
        self.assertIsNone(row["rarity"])

    @patch("universe.router.get_prices", return_value=PRICES)
    def test_member_junk_scan_does_not_leak_stored_manager_isk(
        self, unused_prices, _
    ):
        member = self.pilots["member"]
        director = self.pilots["director"]
        self.moon.monthly_revenue = 50_000_000_000
        self.moon.monthly_net = 49_000_000_000
        self.moon.profit = {
            "output": [
                {
                    "name": "Xenotime",
                    "units": 1,
                    "price": 1.0,
                    "isk": 50_000_000_000,
                }
            ],
            "fuel": [],
            "priced_at": None,
        }
        self.moon.save()
        EveMoonDistribution.objects.filter(moon=self.moon).delete()
        EveMoonDistribution.objects.create(
            moon=self.moon, ore="Xenotime", yield_percent=0.31
        )
        self.assertIsNotNone(
            self.get(director, "/api/universe/moons").json()["moons"][0][
                "monthly_revenue"
            ]
        )
        _store_scan(
            self.moon,
            [SimpleNamespace(ore="Bitumens", quantity=Decimal("0.01"))],
            member.id,
        )
        own = self.get(member, "/api/universe/moons").json()["moons"][0]
        self.assertEqual(own["ores"][0]["ore"], "Bitumens")
        self.assertNotEqual(own["monthly_revenue"], 50_000_000_000)
        self.assertNotIn(
            50_000_000_000,
            [row["isk"] for row in (own["profit"] or {}).get("output", [])],
        )

    def test_newer_scan_by_other_strips_own_contents(self, _):
        member = self.pilots["member"]
        other = self.pilots["sibling_member"]
        scan = EveMoonScan.objects.get(moon=self.moon)
        scan.reported_by = member
        scan.save(update_fields=["reported_by"])
        EveMoonScan.objects.create(
            moon=self.moon,
            raw_text="Xenotime\t0.31",
            reported_by=other,
        )
        body = self.get(member, "/api/universe/moons").json()
        moon = body["moons"][0]
        self.assertIsNone(moon["ores"])
        self.assertIsNone(moon["rarity"])

    def test_own_scan_does_not_enable_contents_filters(self, _):
        member = self.pilots["member"]
        scan = EveMoonScan.objects.get(moon=self.moon)
        scan.reported_by = member
        scan.save(update_fields=["reported_by"])
        body = self.get(
            member,
            "/api/universe/moons?q=xenotime&rarity=64&hide_unprofitable=1",
        ).json()
        self.assertFalse(body["can_view_contents"])
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["rarity_counts"], [])
        self.assertEqual(body["unprofitable_hidden"], 0)

    def _own_scan_moon(self, system, number, ore="Bitumens"):
        moon = self._moon(system, number, ore, 1)
        EveMoonScan.objects.create(
            moon=moon,
            raw_text=f"{ore}\t0.2",
            reported_by=self.pilots["member"],
        )
        return moon

    @patch("universe.router.get_prices", return_value=PRICES)
    def test_own_scan_list_fetches_prices_once(self, get_prices, _):
        member = self.pilots["member"]
        for number in range(1, 3):
            self._own_scan_moon("Teonusude", number)
        with CaptureQueriesContext(connection) as few:
            body = self.get(member, "/api/universe/moons").json()
        self.assertEqual(get_prices.call_count, 1)
        self.assertEqual(sum(1 for row in body["moons"] if row["ores"]), 2)
        for number in range(3, 6):
            self._own_scan_moon("Teonusude", number)
        with CaptureQueriesContext(connection) as many:
            body = self.get(member, "/api/universe/moons").json()
        self.assertEqual(get_prices.call_count, 2)
        self.assertEqual(sum(1 for row in body["moons"] if row["ores"]), 5)
        # Prefetch already loads ores and scans, so extra own-scan rows
        # must not add get_prices queries (several each). A one-query
        # swing between requests is fine (first-request cache warmup).
        self.assertLessEqual(
            abs(len(many.captured_queries) - len(few.captured_queries)),
            2,
        )

    @patch("universe.router.get_prices", return_value=PRICES)
    def test_moons_list_skips_prices_without_own_scan(self, get_prices, _):
        self.get(self.pilots["member"], "/api/universe/moons")
        get_prices.assert_not_called()
        self.get(self.pilots["director"], "/api/universe/moons")
        get_prices.assert_not_called()

    def test_net_orders_and_hides_unprofitable_moons(self, _):
        self.moon.monthly_net = 2_600_000_000
        self.moon.save()
        losing = self._moon("Teonusude", 1, "Bitumens", 300_000_000)
        losing.monthly_net = -65_000_000
        losing.save()
        unpriced = self._moon("Teonusude", 2, "Cinnabar", 900_000_000)
        director = self.pilots["director"]

        body = self.get(director, "/api/universe/moons").json()
        self.assertEqual(
            [m["monthly_net"] for m in body["moons"]],
            [2_600_000_000, -65_000_000, None],
        )
        self.assertEqual(body["unprofitable_hidden"], 0)

        url = "/api/universe/moons?hide_unprofitable=true"
        body = self.get(director, url).json()
        # A moon not priced yet stays: nobody knows it loses ISK.
        self.assertEqual(
            [m["id"] for m in body["moons"]], [self.moon.id, unpriced.id]
        )
        self.assertEqual(body["unprofitable_hidden"], 1)
        counts = {c["rarity"]: c["count"] for c in body["rarity_counts"]}
        self.assertEqual(counts[0], 2)

        body = self.get(director, url + "&rarity=64").json()
        self.assertEqual(body["unprofitable_hidden"], 0)

    def test_pilot_cannot_hide_by_profit(self, _):
        self.moon.monthly_net = -1
        self.moon.save()
        url = "/api/universe/moons?hide_unprofitable=true"
        body = self.get(self.pilots["member"], url).json()
        self.assertEqual(body["total"], 1)
        self.assertIsNone(body["moons"][0]["monthly_net"])
        self.assertIsNone(body["moons"][0]["metenox_kills"])

    def test_profit_lines_and_metenox_kills(self, _):
        self.moon.monthly_net = 1
        self.moon.profit = {
            "output": [
                {"name": "Thulium", "units": 10, "price": 2.5, "isk": 25}
            ],
            "fuel": [
                {"name": "Magmatic Gas", "units": 4, "price": 6.0, "isk": 24}
            ],
            "priced_at": "2026-11-22T10:00:00+00:00",
        }
        self.moon.save()
        now = timezone.now()
        for killmail_id, days in ((1, 90), (2, 12)):
            MetenoxKill.objects.create(
                moon=self.moon,
                killmail_id=killmail_id,
                killmail_hash="h",
                killed_at=now - timedelta(days=days),
                owner_corporation_name=f"Owner {killmail_id}",
                killer_name="Killer",
                attacker_count=34,
            )
        body = self.get(self.pilots["director"], "/api/universe/moons").json()
        moon = body["moons"][0]
        self.assertEqual(moon["profit"]["output"][0]["isk"], 25)
        self.assertEqual(moon["profit"]["fuel"][0]["name"], "Magmatic Gas")
        self.assertEqual(
            [k["killmail_id"] for k in moon["metenox_kills"]], [2, 1]
        )
        self.assertEqual(moon["metenox_kills"][0]["attacker_count"], 34)

    def test_moon_contents_rule(self, _):
        self.assertTrue(can_see_moon_contents(self.pilots["superuser"]))
        self.assertTrue(can_see_moon_contents(self.pilots["steward"]))
        with patch("universe.access.can_use_feature", return_value=False):
            self.assertFalse(can_see_moon_contents(self.pilots["member"]))


class MoonLeakRegressionTests(UniverseFixture):
    """GET /api/moons used to check moons.view twice, so every viewer saw
    every moon's revenue."""

    def test_viewer_without_contents_gets_no_detail(self):
        EveMoon.objects.create(
            system="Amamake",
            planet="VII",
            moon=1,
            monthly_revenue=3_000_000_000,
        )
        with patch("moons.router.can_use_feature", return_value=True), patch(
            "universe.access.can_use_feature", return_value=False
        ):
            response = self.get(self.pilots["member"], "/api/moons")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()[0]["detail"])


def _drill(moon, **overrides):
    """A reported Metenox on `moon`. Ids stay under the reported range."""
    _drill.next_id -= 1
    values = {
        "id": _drill.next_id,
        "system_id": AMAMAKE,
        "system_name": moon.system,
        "type_id": METENOX_TYPE_ID,
        "type_name": "Metenox Moon Drill",
        "name": f"{moon.system} - Metenox Moon Drill",
        "visibility": "alliance",
        "source": "reported",
        "moon": moon,
        "owner_corporation_name": "Drill Corp",
        "owner_alliance_name": "Drill Alliance",
        "reported_at": timezone.now(),
        "last_confirmed_at": timezone.now(),
    }
    values.update(overrides)
    return EveStructure.objects.create(**values)


_drill.next_id = EveStructure.REPORTED_ID_BASE - 20


@patch("structures.reported._catalog_moon_exists", return_value=True)
@patch(ALLOW, return_value=True)
class MetenoxDrillTests(UniverseFixture):
    """A moon-row report stores the moon on the Metenox, and the moons
    list shows that owner only to people who see moon contents."""

    def setUp(self):
        super().setUp()
        self.moon = EveMoon.objects.create(
            system="Amamake", planet="VII", moon=3
        )
        # universe.router.can_use_feature (ALLOW) does not cover this import.
        reported_allow = patch(
            "structures.reported.can_use_feature", return_value=True
        )
        self.reported_allow = reported_allow.start()
        self.addCleanup(reported_allow.stop)

    def _report(self, user, **overrides):
        payload = {
            "system_name": "Amamake",
            "type_id": METENOX_TYPE_ID,
            "corporation_name": "Hostile Drillers",
            "alliance_name": "Hostile Alliance",
            "moon_id": self.moon.id,
        }
        payload.update(overrides)
        return self.send(
            user, "post", "/api/universe/structures/report", payload
        )

    def test_report_stores_the_moon(self, _, unused_catalog):
        response = self._report(self.pilots["member"])
        self.assertEqual(response.status_code, 200, response.content)
        row = EveStructure.objects.get(moon=self.moon)
        self.assertEqual(row.type_id, METENOX_TYPE_ID)
        self.assertEqual(row.owner_corporation_name, "Hostile Drillers")
        self.assertEqual(row.owner_alliance_name, "Hostile Alliance")
        self.assertEqual(row.system_name, "Amamake")

    def test_report_without_a_moon_leaves_the_link_empty(
        self, _, unused_catalog
    ):
        response = self._report(self.pilots["member"], moon_id=None)
        self.assertEqual(response.status_code, 200, response.content)
        row = EveStructure.objects.get(type_id=METENOX_TYPE_ID)
        self.assertIsNone(row.moon_id)

    def test_other_types_ignore_the_moon(self, _, unused_catalog):
        response = self._report(
            self.pilots["member"],
            type_id=35833,
            name="Amamake - Fortizar",
        )
        self.assertEqual(response.status_code, 200, response.content)
        row = EveStructure.objects.get(name="Amamake - Fortizar")
        self.assertIsNone(row.moon_id)

    def test_report_creates_a_moon_from_planet_and_number(
        self, _, unused_catalog
    ):
        before = EveMoon.objects.count()
        response = self._report(
            self.pilots["member"],
            moon_id=None,
            moon_planet="VIII",
            moon_number=12,
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(EveMoon.objects.count(), before + 1)
        moon = EveMoon.objects.get(system="Amamake", planet="VIII", moon=12)
        self.assertEqual(moon.reported_by, self.pilots["member"])
        row = EveStructure.objects.get(moon=moon)
        self.assertEqual(row.type_id, METENOX_TYPE_ID)

    def test_report_reuses_an_existing_moon(self, _, unused_catalog):
        existing = EveMoon.objects.create(
            system="Amamake",
            planet="IX",
            moon=4,
            reported_by=self.pilots["member"],
        )
        before = EveMoon.objects.count()
        response = self._report(
            self.pilots["member"],
            moon_id=None,
            moon_planet="IX",
            moon_number=4,
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(EveMoon.objects.count(), before)
        row = EveStructure.objects.get(moon=existing)
        self.assertEqual(row.moon_id, existing.id)

    def test_report_normalizes_planet_spacing_and_case(
        self, _, unused_catalog
    ):
        before = EveMoon.objects.count()
        response = self._report(
            self.pilots["member"],
            moon_id=None,
            moon_planet=" vii ",
            moon_number=7,
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(EveMoon.objects.count(), before + 1)
        moon = EveMoon.objects.get(system="Amamake", planet="VII", moon=7)
        row = EveStructure.objects.get(moon=moon)
        self.assertEqual(row.moon_id, moon.id)

    def test_report_reuses_canonical_planet_numeral(self, _, unused_catalog):
        existing = EveMoon.objects.create(
            system="Amamake",
            planet="IV",
            moon=2,
            reported_by=self.pilots["member"],
        )
        before = EveMoon.objects.count()
        response = self._report(
            self.pilots["member"],
            moon_id=None,
            moon_planet="IIII",
            moon_number=2,
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(EveMoon.objects.count(), before)
        row = EveStructure.objects.get(moon=existing)
        self.assertEqual(row.moon_id, existing.id)

    def test_report_reuses_moon_when_system_case_differs(
        self, _, unused_catalog
    ):
        existing = EveMoon.objects.create(
            system="Amamake",
            planet="V",
            moon=1,
            reported_by=self.pilots["member"],
        )
        before = EveMoon.objects.count()
        response = self._report(
            self.pilots["member"],
            system_name="amamake",
            moon_id=None,
            moon_planet="V",
            moon_number=1,
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(EveMoon.objects.count(), before)
        row = EveStructure.objects.get(moon=existing)
        self.assertEqual(row.moon_id, existing.id)
        self.assertEqual(row.system_name, "amamake")

    def test_bad_planet_is_rejected(self, _, unused_catalog):
        before = EveStructure.objects.count()
        response = self._report(
            self.pilots["member"],
            moon_id=None,
            moon_planet="XLI",
            moon_number=1,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Roman numeral", response.json()["detail"])
        self.assertEqual(EveStructure.objects.count(), before)

    def test_bad_moon_number_is_rejected(self, _, unused_catalog):
        before = EveStructure.objects.count()
        response = self._report(
            self.pilots["member"],
            moon_id=None,
            moon_planet="VII",
            moon_number=0,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("1 to 200", response.json()["detail"])
        self.assertEqual(EveStructure.objects.count(), before)

    def test_other_types_ignore_planet_and_number(self, _, unused_catalog):
        before = EveMoon.objects.count()
        response = self._report(
            self.pilots["member"],
            type_id=35833,
            name="Amamake - Fortizar II",
            moon_planet="X",
            moon_number=99,
        )
        self.assertEqual(response.status_code, 200, response.content)
        row = EveStructure.objects.get(name="Amamake - Fortizar II")
        self.assertIsNone(row.moon_id)
        self.assertEqual(EveMoon.objects.count(), before)
        self.assertFalse(EveMoon.objects.filter(planet="X", moon=99).exists())

    def test_reported_moon_stays_visible_when_unprofitable_hidden(
        self, _, unused_catalog
    ):
        response = self._report(
            self.pilots["member"],
            moon_id=None,
            moon_planet="VI",
            moon_number=5,
        )
        self.assertEqual(response.status_code, 200, response.content)
        moon = EveMoon.objects.get(system="Amamake", planet="VI", moon=5)
        moon.monthly_net = -1
        moon.save()
        director = self.pilots["director"]
        body = self.get(
            director, "/api/universe/moons?hide_unprofitable=true"
        ).json()
        self.assertIn(moon.id, [row["id"] for row in body["moons"]])

    def test_unknown_moon_is_rejected_and_stores_nothing(
        self, _, unused_catalog
    ):
        before = EveStructure.objects.count()
        response = self._report(self.pilots["member"], moon_id=999999)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(EveStructure.objects.count(), before)

    def test_moon_in_another_system_is_rejected(self, _, unused_catalog):
        other = EveMoon.objects.create(system="Teonusude", planet="I", moon=1)
        before = EveStructure.objects.count()
        response = self._report(self.pilots["member"], moon_id=other.id)
        self.assertEqual(response.status_code, 400)
        self.assertIn("cannot link", response.json()["detail"])
        self.assertEqual(EveStructure.objects.count(), before)

    def test_picking_an_existing_drill_links_the_moon(self, _, unused_catalog):
        row = _drill(self.moon, name="Amamake - standing drill")
        row.moon = None
        row.save(update_fields=["moon"])
        response = self._report(self.pilots["member"], structure_id=row.id)
        self.assertEqual(response.status_code, 200, response.content)
        row.refresh_from_db()
        self.assertEqual(row.moon_id, self.moon.id)

    def test_reporting_another_moon_requires_move_confirmation(
        self, _, unused_catalog
    ):
        other = EveMoon.objects.create(system="Amamake", planet="VIII", moon=2)
        row = _drill(self.moon, name="Amamake - standing drill")
        before = EveStructure.objects.filter(type_id=METENOX_TYPE_ID).count()
        response = self._report(
            self.pilots["member"], structure_id=row.id, moon_id=other.id
        )
        self.assertEqual(response.status_code, 400, response.content)
        detail = response.json()["detail"]
        self.assertIn("Amamake VII-3", detail)
        self.assertIn("Amamake VIII-2", detail)
        self.assertIn("Confirm the move to continue", detail)
        self.assertEqual(
            EveStructure.objects.filter(type_id=METENOX_TYPE_ID).count(),
            before,
        )
        row.refresh_from_db()
        self.assertEqual(row.moon_id, self.moon.id)

    def test_reporting_another_moon_moves_picked_drill_when_confirmed(
        self, _, unused_catalog
    ):
        other = EveMoon.objects.create(system="Amamake", planet="VIII", moon=2)
        row = _drill(self.moon, name="Amamake - standing drill")
        before = EveStructure.objects.filter(type_id=METENOX_TYPE_ID).count()
        response = self._report(
            self.pilots["member"],
            structure_id=row.id,
            moon_id=None,
            moon_planet="VIII",
            moon_number=2,
            move_confirmed=True,
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            EveStructure.objects.filter(type_id=METENOX_TYPE_ID).count(),
            before,
        )
        row.refresh_from_db()
        self.assertEqual(row.moon_id, other.id)
        self.assertEqual(
            EveStructure.objects.filter(moon=self.moon).count(), 0
        )
        self.assertEqual(EveStructure.objects.filter(moon=other).count(), 1)

    def test_reporting_another_moon_refuses_when_target_has_a_drill(
        self, _, unused_catalog
    ):
        other = EveMoon.objects.create(system="Amamake", planet="VIII", moon=2)
        row = _drill(self.moon, name="Amamake - standing drill")
        _drill(other, name="Amamake - other drill")
        response = self._report(
            self.pilots["member"],
            structure_id=row.id,
            moon_id=other.id,
            move_confirmed=True,
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(
            response.json()["detail"],
            "Amamake VIII-2 already has a drill. Clear it first.",
        )
        row.refresh_from_db()
        self.assertEqual(row.moon_id, self.moon.id)
        self.assertEqual(EveStructure.objects.filter(moon=other).count(), 1)

    def test_moon_choices_list_one_system(self, _, unused_catalog):
        EveMoon.objects.create(system="Amamake", planet="VIII", moon=9)
        EveMoon.objects.create(system="amamake", planet="II", moon=1)
        EveMoon.objects.create(system="Taisy", planet="I", moon=3)
        response = self.get(
            self.pilots["member"],
            "/api/universe/moons/choices?system_name=Amamake",
        )
        self.assertEqual(response.status_code, 200, response.content)
        labels = [
            (row["planet"], row["moon"]) for row in response.json()["moons"]
        ]
        self.assertEqual(labels, [("II", 1), ("VII", 3), ("VIII", 9)])
        self.assertTrue(all(row["system"] for row in response.json()["moons"]))

    def test_moon_choices_for_an_unknown_system_are_empty(
        self, _, unused_catalog
    ):
        response = self.get(
            self.pilots["member"], "/api/universe/moons/choices?system_name="
        )
        self.assertEqual(response.json()["moons"], [])
        response = self.get(
            self.pilots["member"],
            "/api/universe/moons/choices?system_name=Nowhere",
        )
        self.assertEqual(response.json()["moons"], [])

    def test_moon_choices_need_moons_view(self, allow, unused_catalog):
        allow.side_effect = (
            lambda unused_user, feature: feature != "moons.view"
        )
        response = self.get(
            self.pilots["member"],
            "/api/universe/moons/choices?system_name=Amamake",
        )
        self.assertEqual(response.status_code, 403)

    def test_refused_reporter_stores_nothing(self, allow, unused_catalog):
        allow.return_value = False
        before = EveStructure.objects.count()
        response = self._report(self.pilots["member"])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(EveStructure.objects.count(), before)

    def test_contents_viewer_sees_the_updated_drill(self, _, unused_catalog):
        empty = self.get(self.pilots["director"], "/api/universe/moons")
        self.assertIsNone(empty.json()["moons"][0]["drill"])
        _drill(
            self.moon,
            owner_corporation_name="Old Corp",
            owner_alliance_name="Old Alliance",
        )
        response = self._report(
            self.pilots["member"],
            corporation_name="New Corp",
            alliance_name="New Alliance",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            EveStructure.objects.filter(
                moon=self.moon, type_id=METENOX_TYPE_ID
            ).count(),
            1,
        )
        body = self.get(self.pilots["director"], "/api/universe/moons").json()[
            "moons"
        ][0]["drill"]
        self.assertEqual(body["corporation_name"], "New Corp")
        self.assertEqual(body["alliance_name"], "New Alliance")
        self.assertIsNotNone(body["last_confirmed_at"])

    def test_rereport_on_moon_updates_one_row(self, _, unused_catalog):
        _drill(self.moon, owner_corporation_name="First")
        self._report(self.pilots["member"], corporation_name="Second")
        self.assertEqual(
            EveStructure.objects.filter(
                moon=self.moon, type_id=METENOX_TYPE_ID
            ).count(),
            1,
        )
        row = EveStructure.objects.get(moon=self.moon)
        self.assertEqual(row.owner_corporation_name, "Second")

    def test_rereport_after_missed_lookup_keeps_one_row(
        self, _, unused_catalog
    ):
        # Two reports can both see no drill before either writes. MariaDB
        # ignores the partial unique constraint, so we lock the moon and
        # retry as an update if the attach still collides. SQLite does
        # enforce the index: hide the existing row on the first lookup
        # so the second report hits that collision path.
        _drill(self.moon, owner_corporation_name="First")
        real = _active_metenox_on_moon
        lookups = {"n": 0}

        def miss_once(moon_id):
            lookups["n"] += 1
            if lookups["n"] == 1:
                return None
            return real(moon_id)

        with patch(
            "structures.reported._active_metenox_on_moon",
            side_effect=miss_once,
        ):
            response = self._report(
                self.pilots["director"], corporation_name="Second"
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            EveStructure.objects.filter(
                moon=self.moon, type_id=METENOX_TYPE_ID
            ).count(),
            1,
        )
        row = EveStructure.objects.get(moon=self.moon)
        self.assertEqual(row.owner_corporation_name, "Second")

    def test_member_rereport_does_not_duplicate_drill(self, _, unused_catalog):
        _drill(self.moon, owner_corporation_name="Seen Corp")
        self._report(self.pilots["member"], corporation_name="Updated Corp")
        self.assertEqual(
            EveStructure.objects.filter(moon=self.moon).count(), 1
        )

    def test_rereport_after_kill_sets_current_again(self, _, unused_catalog):
        now = timezone.now()
        drill = _drill(
            self.moon,
            reported_at=now - timedelta(days=5),
            last_confirmed_at=now - timedelta(days=5),
        )
        MetenoxKill.objects.create(
            moon=self.moon,
            killmail_id=101,
            killed_at=now - timedelta(days=1),
        )
        listing = self.get(
            self.pilots["director"], "/api/universe/moons"
        ).json()["moons"][0]
        self.assertFalse(listing["has_current_drill"])
        self._report(self.pilots["member"])
        listing = self.get(
            self.pilots["director"], "/api/universe/moons"
        ).json()["moons"][0]
        self.assertTrue(listing["has_current_drill"])
        drill.refresh_from_db()
        self.assertEqual(drill.id, EveStructure.objects.get(moon=self.moon).id)

    def test_clear_reported_drill(self, _, unused_catalog):
        _drill(self.moon)
        response = self.send(
            self.pilots["director"],
            "post",
            f"/api/universe/moons/{self.moon.id}/clear-drill",
            {},
        )
        self.assertEqual(response.status_code, 200, response.content)
        moon = self.get(self.pilots["director"], "/api/universe/moons").json()[
            "moons"
        ][0]
        self.assertFalse(moon["has_drill"])

    def test_member_cannot_clear_drill(self, _, unused_catalog):
        _drill(self.moon)
        response = self.send(
            self.pilots["member"],
            "post",
            f"/api/universe/moons/{self.moon.id}/clear-drill",
            {},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"], "You cannot remove moon drills"
        )
        self.assertTrue(
            EveStructure.objects.filter(
                moon=self.moon, deleted__isnull=True
            ).exists()
        )

    def test_clear_requires_structures_view(self, allow, unused_catalog):
        allow.side_effect = (
            lambda unused_user, feature: feature != "structures.view"
        )
        _drill(self.moon)
        response = self.send(
            self.pilots["member"],
            "post",
            f"/api/universe/moons/{self.moon.id}/clear-drill",
            {},
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(
            EveStructure.objects.filter(
                moon=self.moon, deleted__isnull=True
            ).exists()
        )

    def test_clear_unlinks_esi_drill(self, _, unused_catalog):
        drill = _drill(self.moon, id=1050000000099, source="esi")
        response = self.send(
            self.pilots["director"],
            "post",
            f"/api/universe/moons/{self.moon.id}/clear-drill",
            {},
        )
        self.assertEqual(response.status_code, 200, response.content)
        drill.refresh_from_db()
        self.assertIsNone(drill.moon_id)
        self.assertTrue(EveStructure.objects.filter(pk=drill.pk).exists())

    def test_unknown_catalog_moon_is_rejected(self, _, catalog):
        catalog.return_value = False
        before = EveMoon.objects.count()
        response = self._report(
            self.pilots["member"],
            moon_id=None,
            moon_planet="VII",
            moon_number=99,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(EveMoon.objects.count(), before)

    def test_adding_a_moon_requires_moons_view(self, allow, unused_catalog):
        def deny(unused_user, feature):
            return feature != "moons.view"

        allow.side_effect = deny
        self.reported_allow.side_effect = deny
        before = EveStructure.objects.count()
        response = self._report(
            self.pilots["member"],
            moon_id=self.moon.id,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(EveStructure.objects.count(), before)

    def test_structure_view_without_moons_can_report_metenox(
        self, allow, unused_catalog
    ):
        allow.side_effect = (
            lambda unused_user, feature: feature == "structures.view"
        )
        response = self._report(self.pilots["member"], moon_id=None)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIsNone(
            EveStructure.objects.get(type_id=METENOX_TYPE_ID).moon_id
        )

    def test_destroyed_drill_does_not_keep_unprofitable_moon_visible(
        self, _, unused_catalog
    ):
        moon = EveMoon.objects.create(
            system="Amamake",
            planet="IX",
            moon=8,
            monthly_net=-5,
        )
        old = timezone.now() - timedelta(days=5)
        _drill(
            moon,
            reported_at=old,
            last_confirmed_at=old,
        )
        MetenoxKill.objects.create(
            moon=moon,
            killmail_id=202,
            killed_at=timezone.now() - timedelta(days=1),
        )
        director = self.pilots["director"]
        body = self.get(
            director, "/api/universe/moons?hide_unprofitable=true"
        ).json()
        self.assertNotIn(moon.id, [row["id"] for row in body["moons"]])

    def test_match_for_a_moon_returns_only_that_moons_drill(
        self, _, unused_catalog
    ):
        # Default drill names are "{system} - Metenox Moon Drill", so a
        # system-wide match can look like the locked moon's drill.
        target = EveMoon.objects.create(system="Amamake", planet="IV", moon=2)
        other = EveMoon.objects.create(system="Amamake", planet="I", moon=1)
        ours = _drill(target, name="Amamake IV-2 Metenox Moon Drill")
        _drill(other, name="Amamake - Metenox Moon Drill")
        system_wide = self.send(
            self.pilots["member"],
            "post",
            "/api/universe/structures/match",
            {
                "system_name": "Amamake",
                "type_id": METENOX_TYPE_ID,
                "name": "",
            },
        ).json()["candidates"]
        names = {row["name"] for row in system_wide}
        self.assertIn(ours.name, names)
        self.assertIn("Amamake - Metenox Moon Drill", names)
        only_ours = self.send(
            self.pilots["member"],
            "post",
            "/api/universe/structures/match",
            {
                "system_name": "Amamake",
                "type_id": METENOX_TYPE_ID,
                "name": "",
                "moon_id": target.id,
            },
        ).json()["candidates"]
        self.assertEqual([row["id"] for row in only_ours], [ours.id])
        self.assertEqual(only_ours[0]["name"], ours.name)

    def test_match_for_a_moon_without_a_drill_is_empty(
        self, _, unused_catalog
    ):
        empty = EveMoon.objects.create(system="Amamake", planet="V", moon=1)
        _drill(
            EveMoon.objects.create(system="Amamake", planet="I", moon=4),
            name="Amamake - Metenox Moon Drill",
        )
        only_empty = self.send(
            self.pilots["member"],
            "post",
            "/api/universe/structures/match",
            {
                "system_name": "Amamake",
                "type_id": METENOX_TYPE_ID,
                "name": "",
                "moon_id": empty.id,
            },
        ).json()["candidates"]
        self.assertEqual(only_empty, [])

    def test_pilot_does_not_see_drill_owners(self, _, unused_catalog):
        _drill(self.moon)
        moon = self.get(self.pilots["member"], "/api/universe/moons").json()[
            "moons"
        ][0]
        self.assertTrue(moon["has_drill"])
        self.assertEqual(moon["drill"]["corporation_name"], "")
        self.assertEqual(moon["drill"]["alliance_name"], "")
        self.assertIsNone(moon["ores"])

    def test_a_soft_deleted_drill_is_omitted(self, _, unused_catalog):
        drill = _drill(
            self.moon,
            owner_corporation_name="Gone Corp",
        )
        drill.delete()
        moon = self.get(self.pilots["director"], "/api/universe/moons").json()[
            "moons"
        ][0]
        self.assertFalse(moon["has_drill"])
        self.assertIsNone(moon["drill"])

    def test_esi_sync_keeps_the_moon(self, _, unused_catalog):
        self.reported.moon = self.moon
        self.reported.save()
        esi = EveStructure.objects.create(
            id=1050000000002,
            system_id=TU_O0T,
            system_name="TU-O0T",
            type_id=35832,
            type_name="Astrahus",
            name="TU-O0T - Cerulean Cave",
            corporation=self.corp,
        )
        self.assertEqual(absorb_reported_structure(esi), 1)
        esi.refresh_from_db()
        self.assertEqual(esi.moon_id, self.moon.id)
        self.assertFalse(
            EveStructure.objects.filter(id=self.reported.id).exists()
        )

    def test_esi_sync_absorbs_a_metenox_on_its_moon(self, _, unused_catalog):
        # The reported drill and the ESI row are the same Metenox; the
        # one-drill-per-moon constraint must not trip while folding.
        reported = _drill(self.moon, name="Amamake - Deep Drill")
        esi = EveStructure.objects.create(
            id=1050000000003,
            system_id=AMAMAKE,
            system_name="Amamake",
            type_id=METENOX_TYPE_ID,
            type_name="Metenox Moon Drill",
            name="Amamake - Deep Drill",
            corporation=self.corp,
        )
        self.assertEqual(absorb_reported_structure(esi), 1)
        esi.refresh_from_db()
        self.assertEqual(esi.moon_id, self.moon.id)
        self.assertFalse(EveStructure.objects.filter(id=reported.id).exists())
        self.assertEqual(_active_metenox_on_moon(self.moon.id).id, esi.id)

    def test_drill_owner_hidden_when_structure_is_not_visible(
        self, _, unused_catalog
    ):
        # A sibling corporation's private drill: the director sees moon
        # contents but not that structure, so the owner stays unnamed.
        _drill(
            self.moon,
            visibility="private",
            corporation=self.sibling,
            owner_corporation_name="",
        )
        moon = self.get(self.pilots["director"], "/api/universe/moons").json()[
            "moons"
        ][0]
        self.assertTrue(moon["has_drill"])
        self.assertEqual(moon["drill"]["corporation_name"], "")
        listing = self.get(
            self.pilots["superuser"], "/api/universe/moons"
        ).json()["moons"][0]
        self.assertEqual(
            listing["drill"]["corporation_name"], "Soltech Armada"
        )

    def test_cannot_clear_a_drill_the_caller_cannot_see(
        self, _, unused_catalog
    ):
        drill = _drill(
            self.moon,
            visibility="private",
            corporation=self.sibling,
        )
        response = self.send(
            self.pilots["director"],
            "post",
            f"/api/universe/moons/{self.moon.id}/clear-drill",
            {},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["detail"], "No drill is reported on this moon"
        )
        drill.refresh_from_db()
        self.assertIsNone(drill.deleted)
        self.assertEqual(drill.moon_id, self.moon.id)

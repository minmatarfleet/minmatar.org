"""Chiefs edit their group's qualification requirements on the site (#3001)."""

import json
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.db import DatabaseError, connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from eveuniverse.models import EveCategory, EveGroup, EveType

from eveonline.models import EveLocation
from audit.models import AuditEntry
from tribes.helpers.requirement_edit import (
    ShipInput,
    SkillInput,
    add_requirement,
)
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupRequirement,
    TribeGroupRequirementAssetType,
)
from tribes.tests.test_chief_volunteers import (  # noqa: F401  # pylint: disable=unused-import
    _auth,
    _pilot,
    setUpModule,
)


class RequirementEditTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.chief = _pilot("chief", 95001, "Tribe Chief")
        self.pilot = _pilot("plain", 95002, "Plain Pilot")
        self.tribe = Tribe.objects.create(
            name="Capitals",
            slug="capitals-req",
            group=Group.objects.create(name="Capitals"),
            chief=self.chief,
        )
        self.group = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Dreads",
            code="capitals-req.dreads",
            group=Group.objects.create(name="Dreads"),
        )
        skills = EveGroup.objects.create(
            id=257,
            name="Spaceship Command",
            published=True,
            eve_category=EveCategory.objects.create(
                id=16, name="Skill", published=True
            ),
        )
        ships = EveGroup.objects.create(
            id=485,
            name="Dreadnought",
            published=True,
            eve_category=EveCategory.objects.create(
                id=6, name="Ship", published=True
            ),
        )
        self.skill = EveType.objects.create(
            id=20525,
            name="Minmatar Dreadnought",
            eve_group=skills,
            published=True,
        )
        self.ship = EveType.objects.create(
            id=19722, name="Naglfar", eve_group=ships, published=True
        )
        self.staging = EveLocation.objects.create(
            location_id=1022167642188,
            location_name="Amamake - Staging",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            short_name="Amamake",
            staging_active=True,
        )
        self.base = f"/api/tribes/groups/{self.group.pk}/requirements"

    def _send(self, method, url, user, body=None):
        return getattr(self.client, method)(
            url,
            data=json.dumps(body) if body is not None else None,
            content_type="application/json",
            **(_auth(user) if user else {}),
        )

    def _body(self, level=4, locations=()):
        return {
            "qualifying_skills": [
                {"skill_type_id": self.skill.id, "minimum_level": level}
            ],
            "asset_types": [
                {"type_id": self.ship.id, "location_ids": list(locations)}
            ],
        }

    def test_chief_adds_a_requirement(self):
        response = self._send(
            "post",
            self.base,
            self.chief,
            self._body(locations=[self.staging.pk]),
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(len(body["requirements"]), 1)
        requirement = body["requirements"][0]
        self.assertEqual(
            requirement["qualifying_skills"],
            [
                {
                    "skill_type_id": self.skill.id,
                    "skill_name": "Minmatar Dreadnought",
                    "minimum_level": 4,
                }
            ],
        )
        self.assertEqual(
            requirement["asset_types"][0]["location_ids"], [self.staging.pk]
        )
        self.assertEqual(
            body["locations"],
            [
                {
                    "location_id": self.staging.pk,
                    "name": "Amamake - Staging",
                    "active": True,
                }
            ],
        )

    def test_chief_replaces_and_removes_a_requirement(self):
        self._send("post", self.base, self.chief, self._body())
        requirement = TribeGroupRequirement.objects.get(tribe_group=self.group)
        url = f"{self.base}/{requirement.pk}"
        body = self._send(
            "put",
            url,
            self.chief,
            {
                "qualifying_skills": [
                    {"skill_type_id": self.skill.id, "minimum_level": 5}
                ]
            },
        ).json()
        self.assertEqual(body["requirements"][0]["asset_types"], [])
        self.assertEqual(
            body["requirements"][0]["qualifying_skills"][0]["minimum_level"], 5
        )
        body = self._send("delete", url, self.chief).json()
        self.assertEqual(body["requirements"], [])

    def _assert_refused(self, user):
        existing = TribeGroupRequirement.objects.create(tribe_group=self.group)
        one = f"{self.base}/{existing.pk}"
        for method, url in (
            ("get", self.base),
            ("post", self.base),
            ("put", one),
            ("delete", one),
        ):
            with self.subTest(method=method):
                response = self._send(
                    method,
                    url,
                    user,
                    self._body() if method in ("post", "put") else None,
                )
                self.assertEqual(response.status_code, 403)
        self.assertEqual(
            list(TribeGroupRequirement.objects.values_list("pk", flat=True)),
            [existing.pk],
        )
        self.assertFalse(existing.qualifying_skills.exists())

    def test_plain_pilots_are_refused_and_nothing_changes(self):
        self._assert_refused(self.pilot)

    def test_a_chief_of_another_group_in_the_tribe_is_refused(self):
        other = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Carriers",
            code="capitals-req.carriers",
            group=Group.objects.create(name="Carriers"),
        )
        TribeGroupChief.objects.create(
            tribe_group=other, region="EU", user=self.pilot
        )
        self._assert_refused(self.pilot)

    def test_changes_are_audited_with_what_changed(self):
        self._send("post", self.base, self.chief, self._body(level=5))
        requirement = TribeGroupRequirement.objects.get(tribe_group=self.group)
        self._send(
            "put",
            f"{self.base}/{requirement.pk}",
            self.chief,
            self._body(level=3, locations=[self.staging.pk]),
        )
        self._send("delete", f"{self.base}/{requirement.pk}", self.chief)
        summaries = list(
            AuditEntry.objects.filter(user=self.chief)
            .order_by("pk")
            .values_list("summary", flat=True)
        )
        prefix = f"Requirement {requirement.pk} of Capitals / Dreads: "
        self.assertEqual(
            summaries,
            [
                prefix + "added Minmatar Dreadnought V; Naglfar",
                prefix + "Minmatar Dreadnought V; Naglfar -> "
                "Minmatar Dreadnought III; Naglfar @ Amamake - Staging",
                prefix + "removed Minmatar Dreadnought III; "
                "Naglfar @ Amamake - Staging",
            ],
        )

    @patch("eveonline.helpers.universe.live_esi_allowed", return_value=True)
    @patch.object(
        EveType.objects, "get_or_create_esi", side_effect=OSError("ESI down")
    )
    def test_an_esi_outage_is_not_reported_as_not_a_ship(self, esi, live):
        # 99999 isn't stored yet, so the save asks ESI for it.
        body = {"asset_types": [{"type_id": 99999, "location_ids": []}]}
        response = self._send("post", self.base, self.chief, body)
        self.assertEqual(response.status_code, 502, response.content)
        detail = response.json()["detail"]
        self.assertIn("ESI didn't answer", detail)
        self.assertNotIn("isn't a ship", detail)
        self.assertNotIn("Discord", detail)
        self.assertFalse(TribeGroupRequirement.objects.exists())
        self.assertTrue(live.called)
        esi.assert_called_once_with(id=99999)

    @patch("eveonline.helpers.universe.live_esi_allowed", return_value=True)
    @patch.object(
        EveType.objects,
        "get_or_create_esi",
        side_effect=DatabaseError("disk full"),
    )
    def test_a_database_error_is_not_reported_as_an_esi_outage(self, *_mocks):
        body = {"asset_types": [{"type_id": 99999, "location_ids": []}]}
        with self.assertRaises(DatabaseError):
            add_requirement(self.group, [], [ShipInput(99999)], self.chief)
        self.client.raise_request_exception = False
        response = self._send("post", self.base, self.chief, body)
        self.assertEqual(response.status_code, 500, response.content)
        self.assertNotIn(b"ESI", response.content)

    def test_the_editor_costs_the_same_with_more_requirements(self):
        def queries_for_get():
            with CaptureQueriesContext(connection) as captured:
                response = self._send("get", self.base, self.chief)
            self.assertEqual(response.status_code, 200, response.content)
            return len(captured)

        add_requirement(
            self.group,
            [SkillInput(self.skill.id, 3)],
            [ShipInput(self.ship.id)],
            self.chief,
        )
        one = queries_for_get()
        for _ in range(4):
            add_requirement(
                self.group,
                [SkillInput(self.skill.id, 3)],
                [ShipInput(self.ship.id)],
                self.chief,
            )
        self.assertEqual(queries_for_get(), one)

    def test_anonymous_is_refused(self):
        self.assertEqual(self._send("get", self.base, None).status_code, 401)

    def test_saving_keeps_a_stored_asset_type_that_is_not_a_ship(self):
        # Older requirements from the admin can name other categories.
        charges = EveGroup.objects.create(
            id=86,
            name="Frequency Crystal",
            published=True,
            eve_category=EveCategory.objects.create(
                id=8, name="Charge", published=True
            ),
        )
        crystal = EveType.objects.create(
            id=12822, name="Gleam L", eve_group=charges, published=True
        )
        requirement = TribeGroupRequirement.objects.create(
            tribe_group=self.group
        )
        TribeGroupRequirementAssetType.objects.create(
            requirement=requirement, eve_type=crystal
        )
        body = {"asset_types": [{"type_id": crystal.id, "location_ids": []}]}
        response = self._send(
            "put", f"{self.base}/{requirement.pk}", self.chief, body
        )
        self.assertEqual(response.status_code, 200, response.content)
        # A new requirement still takes ships only.
        response = self._send("post", self.base, self.chief, body)
        self.assertEqual(response.status_code, 400)
        self.assertIn("isn't a ship", response.json()["detail"])

    def test_an_inactive_staging_is_listed_by_name_and_can_be_removed(self):
        old = EveLocation.objects.create(
            location_id=1022167642199,
            location_name="Old - Staging",
            solar_system_id=30002538,
            solar_system_name="Old",
            short_name="Old",
            staging_active=False,
        )
        EveLocation.objects.create(
            location_id=1022167642200,
            location_name="Unused - Staging",
            solar_system_id=30002539,
            solar_system_name="Unused",
            short_name="Unused",
            staging_active=False,
        )
        requirement = TribeGroupRequirement.objects.create(
            tribe_group=self.group
        )
        row = TribeGroupRequirementAssetType.objects.create(
            requirement=requirement, eve_type=self.ship
        )
        row.locations.set([old.pk])
        # The editor lists it by name, marked inactive; other inactive
        # locations stay out.
        locations = self._send("get", self.base, self.chief).json()[
            "locations"
        ]
        self.assertEqual(
            locations,
            [
                {
                    "location_id": self.staging.pk,
                    "name": "Amamake - Staging",
                    "active": True,
                },
                {
                    "location_id": old.pk,
                    "name": "Old - Staging",
                    "active": False,
                },
            ],
        )
        # Ticked, it stays.
        url = f"{self.base}/{requirement.pk}"
        response = self._send(
            "put",
            url,
            self.chief,
            self._body(level=5, locations=[self.staging.pk, old.pk]),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            sorted(
                requirement.asset_types.get().locations.values_list(
                    "location_id", flat=True
                )
            ),
            sorted([self.staging.pk, old.pk]),
        )
        # Unticked, it goes.
        response = self._send(
            "put", url, self.chief, self._body(locations=[self.staging.pk])
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            list(
                requirement.asset_types.get().locations.values_list(
                    "location_id", flat=True
                )
            ),
            [self.staging.pk],
        )
        # Naming an inactive staging that wasn't stored is still refused.
        response = self._send(
            "put", url, self.chief, self._body(locations=[old.pk])
        )
        self.assertEqual(response.status_code, 400)

    def test_bad_input_is_refused_with_a_reason(self):
        cases = {
            "empty": {},
            "level": self._body(level=6),
            "not a skill": {
                "qualifying_skills": [
                    {"skill_type_id": self.ship.id, "minimum_level": 1}
                ]
            },
            "not a ship": {"asset_types": [{"type_id": self.skill.id}]},
            "not staging": self._body(locations=[123]),
            "twice": {
                "qualifying_skills": [
                    {"skill_type_id": self.skill.id, "minimum_level": 1},
                    {"skill_type_id": self.skill.id, "minimum_level": 2},
                ]
            },
        }
        for name, body in cases.items():
            with self.subTest(name):
                response = self._send("post", self.base, self.chief, body)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["detail"])
        self.assertFalse(TribeGroupRequirement.objects.exists())

    def test_a_requirement_of_another_group_is_not_found(self):
        other = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Carriers",
            code="capitals-req.carriers",
            group=Group.objects.create(name="Carriers"),
        )
        foreign = TribeGroupRequirement.objects.create(tribe_group=other)
        response = self._send(
            "delete", f"{self.base}/{foreign.pk}", self.chief
        )
        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            TribeGroupRequirement.objects.filter(pk=foreign.pk).exists()
        )

    def test_the_group_page_still_shows_the_requirements(self):
        self._send("post", self.base, self.chief, self._body())
        body = self.client.get(
            f"/api/tribes/{self.tribe.pk}/groups/{self.group.pk}",
            **_auth(self.pilot),
        ).json()
        self.assertEqual(len(body["requirements"]), 1)

"""Fitting skill plans (Minimum / Optimal) and the fleet role hook."""

from django.contrib.auth.models import User
from django.core.cache import cache
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from capabilities import services
from capabilities.engine.requirements import SP_TOTAL, Requirements, Row
from capabilities.models import FittingRequirementSet
from capabilities.skill_plan import (
    GROUP_CORE_SKILLSET,
    GROUP_FIT,
    GROUP_FLY,
    build_plan,
    core_skillset_targets,
)
from capabilities.tests.helpers import (
    fixture_eft,
    fixture_sde,
    store_fixture_snapshot,
)
from eveonline.models import EveCharacter, EveCharacterSkill, EveSkillset
from fittings.fleet_role import FleetRole
from fittings.forms import EveFittingAdminForm
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting

SDE = fixture_sde()
BIFROST = 37480
GUARDIAN = 11987


def make_fit(name, ship_id, fleet_role=None):
    eft = fixture_eft(name)
    return EveFitting.objects.create(
        name=EveFitting.fitting_name_from_eft(eft),
        ship_id=ship_id,
        description="",
        eft_format=eft,
        fleet_role=fleet_role,
    )


class BuildPlanTestCase(TestCase):
    """The pure tier builder."""

    def test_minimum_and_optimal_split(self):
        req = Requirements(
            capability="Tackle",
            tank_layers=[],
            rows={
                1: Row(skill=1, name="Hull", required_level=3),
                2: Row(skill=2, name="Module", fit_level=2, optimal_level=4),
                3: Row(skill=3, name="Support", core_level=3, optimal_level=5),
            },
            alternatives={},
            alternative_requirements={},
        )
        names = {1: "Hull", 2: "Module", 3: "Support", 4: "Core"}
        plan = build_plan(
            req,
            fly={1: 3},
            core_skillset={4: 2},
            ranks={},
            prereqs={},
            names=names,
        )
        minimum = {s["skill_id"]: s for s in plan["minimum"]["skills"]}
        self.assertEqual(3, minimum[1]["level"])
        self.assertEqual(GROUP_FLY, minimum[1]["group"])
        self.assertEqual(GROUP_FIT, minimum[2]["group"])
        self.assertEqual(GROUP_CORE_SKILLSET, minimum[4]["group"])
        optimal = {
            s["skill_id"]: s["level"] for s in plan["optimal"]["skills"]
        }
        # Optimal is only the levels past Minimum.
        self.assertEqual({2: 4, 3: 5}, optimal)
        self.assertEqual(
            "Module III\nModule IV",
            "\n".join(plan["optimal"]["eve_text"].splitlines()[:2]),
        )

    def test_core_skillset_lines(self):
        skillset = EveSkillset(
            name="Magic 14",
            skills="CPU Management 4\nCPU Management 5\nUnknown Skill 3",
            total_skill_points=0,
        )
        self.assertEqual(
            {3426: 5},
            core_skillset_targets(skillset, {"cpu management": 3426}),
        )


class FittingSkillPlanEndpointTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        store_fixture_snapshot()

    def test_role_fit_outside_doctrines(self):
        fitting = make_fit("mjfg_bifrost", BIFROST, FleetRole.FLEET_DISRUPTION)
        response = self.client.get(f"/api/fittings/{fitting.id}/skill-plan")
        self.assertEqual(200, response.status_code, response.content)
        data = response.json()
        self.assertEqual("fleet-disruption", data["fleet_role"])
        minimum = data["minimum"]
        self.assertGreater(len(minimum["skills"]), 0)
        self.assertGreater(minimum["days"], 0)
        hull_skills = SDE.required_skills(BIFROST)
        flown = {
            s["skill_id"]: s
            for s in minimum["skills"]
            if s["group"] == GROUP_FLY
        }
        for skill, level in hull_skills.items():
            self.assertGreaterEqual(flown[skill]["level"], level)
        # A role fit is rated on demand: no stored set, so readiness and
        # the Training tab never see it.
        self.assertFalse(
            FittingRequirementSet.objects.filter(fitting=fitting).exists()
        )
        steps = len(minimum["eve_text"].splitlines())
        self.assertGreaterEqual(steps, len(minimum["skills"]))

    def test_core_skillset_joins_minimum(self):
        EveSkillset.objects.create(
            name="Magic 14",
            skills="CPU Management 5\nPower Grid Management 5",
            total_skill_points=0,
        )
        fitting = make_fit("mjfg_bifrost", BIFROST)
        data = self.client.get(f"/api/fittings/{fitting.id}/skill-plan").json()
        self.assertEqual("Magic 14", data["core_skillset"])
        levels = {s["name"]: s["level"] for s in data["minimum"]["skills"]}
        self.assertEqual(5, levels["CPU Management"])
        self.assertEqual(5, levels["Power Grid Management"])

    def test_doctrine_fit_reads_stored_set(self):
        fitting = make_fit("guardian", GUARDIAN)
        doctrine = EveDoctrine.objects.create(
            name="Armor", type="strategic", description=""
        )
        EveDoctrineFitting.objects.create(
            doctrine=doctrine, fitting=fitting, role="support"
        )
        rs = services.recompute_fitting(fitting.id)
        self.assertIsNotNone(rs)
        data = self.client.get(f"/api/fittings/{fitting.id}/skill-plan").json()
        stored = {
            row.skill_id: max(
                row.required_level, row.fit_level, row.core_level
            )
            for row in rs.rows.all()
        }
        minimum = {
            s["skill_id"]: s["level"] for s in data["minimum"]["skills"]
        }
        for skill, level in stored.items():
            if level:
                self.assertGreaterEqual(minimum[skill], level)

    def test_override_refreshes_a_cached_role_fit_plan(self):
        fitting = make_fit("mjfg_bifrost", BIFROST, FleetRole.FLEET_DISRUPTION)
        url = f"/api/fittings/{fitting.id}/skill-plan"
        before = self.client.get(url).json()
        category, _ = EveCategory.objects.get_or_create(
            id=16, defaults={"name": "Skill", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=1210,
            defaults={
                "name": "Targeting",
                "published": True,
                "eve_category": category,
            },
        )
        skill = EveType.objects.create(
            id=SDE.resolve("Signature Analysis"),
            name="Signature Analysis",
            published=True,
            eve_group=group,
        )
        fitting.skill_overrides.create(
            skill=skill, action="set_level", tier="core", level=5
        )
        after = self.client.get(url).json()
        levels = {s["name"]: s["level"] for s in after["minimum"]["skills"]}
        self.assertEqual(5, levels["Signature Analysis"])
        self.assertNotEqual(before["minimum"], after["minimum"])

    def test_structure_fit_is_404_even_with_a_snapshot(self):
        """The snapshot is loaded, so only the hull being a structure 404s."""
        ship = make_fit("mjfg_bifrost", BIFROST)
        for role in (None, FleetRole.FLEET_SUPPORT):
            fitting = EveFitting.objects.create(
                name=f"Home staging {role}",
                ship_id=35833,
                description="",
                eft_format=f"[Fortizar, Home staging {role}]\nStandup Market Hub I\n",
                fleet_role=role,
            )
            url = f"/api/fittings/{fitting.id}/skill-plan"
            response = self.client.get(url)
            self.assertEqual(404, response.status_code, response.content)
        response = self.client.get(f"/api/fittings/{ship.id}/skill-plan")
        self.assertEqual(200, response.status_code, response.content)

    def _character(self, user, character_id, name, levels):
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        EveCharacterSkill.objects.bulk_create(
            EveCharacterSkill(
                character=character,
                skill_id=skill,
                skill_name=str(skill),
                skill_level=level,
                skill_points=0,
            )
            for skill, level in levels.items()
        )
        return character

    def _plan(self, fitting, signed_in=True, query=""):
        headers = (
            {"HTTP_AUTHORIZATION": f"Bearer {self.token}"} if signed_in else {}
        )
        response = self.client.get(
            f"/api/fittings/{fitting.id}/skill-plan{query}", **headers
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def test_sp_is_the_whole_plan_and_signed_out_has_no_pilot(self):
        data = self._plan(make_fit("mjfg_bifrost", BIFROST), signed_in=False)
        self.assertEqual(
            sum(
                SP_TOTAL[s["level"]] * SDE.skill_rank(s["skill_id"])
                for s in data["minimum"]["skills"]
            ),
            data["minimum"]["sp"],
        )
        self.assertGreater(data["optimal"]["sp"], 0)
        self.assertIsNone(data["pilot"])

    def test_pilot_plan_leaves_out_trained_skills(self):
        fitting = make_fit("mjfg_bifrost", BIFROST)
        whole = self._plan(fitting, signed_in=False)
        first, partly = [
            s for s in whole["minimum"]["skills"] if s["level"] > 1
        ][:2]
        self._character(
            self.user,
            7001,
            "Trained Some",
            {first["skill_id"]: 5, partly["skill_id"]: partly["level"] - 1},
        )
        data = self._plan(fitting)
        pilot = data["pilot"]
        self.assertEqual("Trained Some", pilot["name"])
        left = {s["skill_id"]: s for s in pilot["minimum"]["skills"]}
        self.assertNotIn(first["skill_id"], left)
        # The level the pilot has, for "IV to V"; from no skills it is 0.
        self.assertEqual(0, partly["have"])
        self.assertEqual(
            {**partly, "have": partly["level"] - 1}, left[partly["skill_id"]]
        )
        done = SP_TOTAL[first["level"]] * SDE.skill_rank(
            first["skill_id"]
        ) + SP_TOTAL[partly["level"] - 1] * SDE.skill_rank(partly["skill_id"])
        self.assertEqual(whole["minimum"]["sp"] - done, pilot["minimum"]["sp"])
        self.assertLess(pilot["minimum"]["days"], whole["minimum"]["days"])
        self.assertNotIn(f"{first['name']} I\n", pilot["minimum"]["eve_text"])
        # The whole plan stays the same for everybody.
        self.assertEqual(whole["minimum"], data["minimum"])

    def test_pilot_with_everything_has_nothing_left(self):
        fitting = make_fit("mjfg_bifrost", BIFROST)
        whole = self._plan(fitting, signed_in=False)
        self._character(
            self.user,
            7001,
            "Trained All",
            {
                s["skill_id"]: 5
                for tier in ("minimum", "optimal")
                for s in whole[tier]["skills"]
            },
        )
        pilot = self._plan(fitting)["pilot"]
        for tier in ("minimum", "optimal"):
            self.assertEqual([], pilot[tier]["skills"])
            self.assertEqual(0, pilot[tier]["sp"])

    def test_another_character_can_be_picked_but_only_your_own(self):
        fitting = make_fit("mjfg_bifrost", BIFROST)
        skill = next(iter(SDE.required_skills(BIFROST)))
        self._character(self.user, 7001, "Alpha", {skill: 1})
        self._character(self.user, 7002, "Beta", {skill: 1})
        stranger = User.objects.create(username="stranger")
        self._character(stranger, 7003, "Stranger", {skill: 5})
        for asked, name in ((7002, "Beta"), (7003, "Alpha")):
            data = self._plan(fitting, query=f"?character_id={asked}")
            self.assertEqual(name, data["pilot"]["name"])

    def test_a_pilot_without_known_skills_gets_the_whole_plan(self):
        self._character(self.user, 7001, "Unread", {})
        data = self._plan(make_fit("mjfg_bifrost", BIFROST))
        self.assertIsNone(data["pilot"])

    def test_not_found(self):
        response = self.client.get("/api/fittings/999999/skill-plan")
        self.assertEqual(404, response.status_code)


class NoSdeTestCase(TestCase):
    def test_no_snapshot_is_404(self):
        cache.clear()
        fitting = make_fit("mjfg_bifrost", BIFROST)
        response = self.client.get(f"/api/fittings/{fitting.id}/skill-plan")
        self.assertEqual(404, response.status_code)


class FleetRoleHookTestCase(TestCase):
    def test_fitting_api_returns_fleet_role(self):
        fitting = make_fit("mjfg_bifrost", BIFROST, FleetRole.FLEET_DISRUPTION)
        data = self.client.get(f"/api/fittings/{fitting.id}").json()
        self.assertEqual("fleet-disruption", data["fleet_role"])
        listed = {
            row["id"]: row for row in self.client.get("/api/fittings/").json()
        }
        self.assertEqual("fleet-disruption", listed[fitting.id]["fleet_role"])

    def test_one_fit_per_hull_in_a_role(self):
        holder = make_fit("mjfg_bifrost", BIFROST, FleetRole.FLEET_DISRUPTION)
        other = EveFitting.objects.create(
            name="[FL33T] Other Bifrost",
            ship_id=BIFROST,
            description="",
            eft_format="[Bifrost, [FL33T] Other Bifrost]\n",
        )
        form = EveFittingAdminForm(
            data={
                "eft_format": other.eft_format,
                "description": "",
                "fleet_role": FleetRole.FLEET_DISRUPTION,
                "capability": "",
            },
            instance=other,
        )
        form.is_valid()
        self.assertIn("fleet_role", form.errors)
        self.assertIn(holder.name, str(form.errors["fleet_role"]))

    def test_same_hull_in_two_roles(self):
        make_fit("mjfg_bifrost", BIFROST, FleetRole.FLEET_DISRUPTION)
        other = EveFitting.objects.create(
            name="[FL33T] Links Bifrost",
            ship_id=BIFROST,
            description="",
            eft_format="[Bifrost, [FL33T] Links Bifrost]\n",
        )
        form = EveFittingAdminForm(
            data={
                "eft_format": other.eft_format,
                "description": "",
                "fleet_role": FleetRole.FLEET_SUPPORT,
                "capability": "",
            },
            instance=other,
        )
        form.is_valid()
        self.assertNotIn("fleet_role", form.errors)

    def test_structure_fit_has_no_plan_and_does_not_error(self):
        """Structures are outside the SDE snapshot: a 404, not a crash."""
        fitting = EveFitting.objects.create(
            name="Home staging",
            ship_id=35833,
            description="",
            eft_format="[Fortizar, Home staging]\nStandup Market Hub I\n",
        )
        response = self.client.get(f"/api/fittings/{fitting.id}/skill-plan")
        self.assertEqual(404, response.status_code, response.content)

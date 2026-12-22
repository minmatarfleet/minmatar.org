"""Skill plans: Readiness ownership, import, links, delete, retire and the
pilot's readiness views."""

import json
from importlib import import_module

from django.apps import apps
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from esi.models import Token
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import auth_headers
from applications.l3arn import L3ARN_CORPORATION_NAME
from audit.models import AuditEntry
from capabilities.models import (
    CapabilitySkill,
    CharacterFittingReadiness,
    FittingRequirementSet,
)
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCharacterSkill,
    EveCharacterSkillset,
    EveCorporation,
    EveSkillset,
)
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from groups.features.registry import FEATURE_DEFINITIONS
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
)
from groups.management.commands.sync_pilot_features import (
    Command as SyncPilotFeaturesCommand,
)
from groups.models import PilotFeature
from learning.models import SkillPlanLink
from learning.skill_plans import parse_plan_text
from srp.models import ShipReimbursementProgram
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from users.helpers import add_user_permission

BASE = "/api/learning/manage"
VIEW = "/api/learning/skill-plans"


def make_skills():
    category = EveCategory.objects.create(id=16, name="Skill", published=True)
    group = EveGroup.objects.create(
        id=255, name="Gunnery", eve_category=category, published=True
    )
    skills = {}
    for index, name in enumerate(
        ("Gunnery", "Small Projectile Turret", "Spaceship Command"), 3300
    ):
        skills[name] = EveType.objects.create(
            id=index, name=name, eve_group=group, published=True
        )
    return skills


class SkillPlanTestCase(TestCase):
    def setUp(self):
        super().setUp()
        clear_feature_cache()
        self.skills = make_skills()
        tribe = Tribe.objects.create(
            name="Pulse", slug="pulse", chief=User.objects.create(username="c")
        )
        self.readiness = TribeGroup.objects.create(
            tribe=tribe, name="Readiness", code="pulse.readiness"
        )
        SyncPilotFeaturesCommand().handle()
        clear_feature_cache()
        self.outsider = User.objects.create(username="outsider")
        self.doctrine = EveDoctrine.objects.create(
            name="Armor", type="strategic", description=""
        )
        self.fitting = EveFitting.objects.create(
            name="[FL33T] Rifter",
            ship_id=587,
            description="",
            eft_format="[Rifter, [FL33T] Rifter]\n",
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=self.fitting, role="dps"
        )
        self.plan = EveSkillset.objects.create(
            name="Rifter basics",
            skills="Gunnery 4\nSmall Projectile Turret 3",
            total_skill_points=1,
        )

    def _join(self, user=None):
        TribeGroupMembership.objects.create(
            user=user or self.user,
            tribe_group=self.readiness,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        clear_feature_cache()

    def _call(self, method, path, body=None, user=None):
        kwargs = {"content_type": "application/json"}
        data = json.dumps(body) if body is not None else None
        return getattr(self.client, method)(
            path, data, **kwargs, **auth_headers(user or self.user)
        )


class OwnershipTests(SkillPlanTestCase):
    def test_default_group_is_readiness(self):
        self.assertEqual(
            FEATURE_DEFINITIONS["skillsets.manage"].default_tribe_group_codes,
            ("pulse.readiness",),
        )
        feature = PilotFeature.objects.get(code="skillsets.manage")
        self.assertEqual(
            list(feature.tribe_groups.values_list("code", flat=True)),
            ["pulse.readiness"],
        )
        self.assertFalse(can_use_feature(self.user, "skillsets.manage"))
        self._join()
        self.assertTrue(can_use_feature(self.user, "skillsets.manage"))

    def test_grant_migration_keeps_thinkspeak(self):
        migration = import_module(
            "learning.migrations.0009_grant_skillsets_manage_to_readiness"
        )
        tribe = Tribe.objects.get(slug="pulse")
        thinkspeak = TribeGroup.objects.create(
            tribe=tribe, name="Thinkspeak", code="pulse.thinkspeak"
        )
        feature = PilotFeature.objects.get(code="skillsets.manage")
        feature.tribe_groups.set([thinkspeak])
        migration.grant_to_readiness(apps, None)
        self.assertEqual(
            set(feature.tribe_groups.values_list("code", flat=True)),
            {"pulse.thinkspeak", "pulse.readiness"},
        )
        migration.grant_to_readiness(apps, None)
        self.assertEqual(feature.tribe_groups.count(), 2)


class ImportTests(SkillPlanTestCase):
    def test_parses_arabic_and_roman_levels(self):
        result = parse_plan_text(
            "Gunnery 5\nsmall projectile turret IV\n\n  Spaceship Command  iii "
        )
        self.assertEqual(result.errors, [])
        self.assertEqual(
            result.skills,
            [
                ("Gunnery", 5),
                ("Small Projectile Turret", 4),
                ("Spaceship Command", 3),
            ],
        )

    def test_bad_lines_are_named(self):
        result = parse_plan_text(
            "Gunnery\nGunnery 6\nGunnery VI\nNo Such Skill 3\n"
            "Gunnery five\nSpaceship Command 2"
        )
        reasons = {line: reason for line, _, reason in result.errors}
        self.assertEqual(set(reasons), {1, 2, 3, 4, 5})
        self.assertIn("Unknown skill", reasons[4])
        self.assertIn("not a level", reasons[5])
        self.assertEqual(result.skills, [("Spaceship Command", 2)])

    def test_duplicate_keeps_highest(self):
        result = parse_plan_text("Gunnery 2\nGunnery 5")
        self.assertEqual(result.skills, [("Gunnery", 5)])
        self.assertEqual(len(result.warnings), 1)

    def test_line_limits(self):
        long_line = "Gunnery " + "x" * 300 + " 3"
        self.assertEqual(len(parse_plan_text(long_line).errors), 1)
        many = "\n".join(["Gunnery 3"] * 600)
        result = parse_plan_text(many)
        self.assertTrue(any("Too many" in r for _, _, r in result.errors))

    def test_preview_endpoint(self):
        self._join()
        response = self._call(
            "post",
            f"{BASE}/skillsets/import-preview",
            {"text": "Gunnery 5\nBogus 3"},
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["skills"], [{"name": "Gunnery", "level": 5}])
        self.assertEqual(body["errors"][0]["line"], 2)
        self.assertEqual(SkillPlanLink.objects.count(), 0)

    def test_preview_denied_and_bounded(self):
        denied = self._call(
            "post", f"{BASE}/skillsets/import-preview", {"text": "Gunnery 5"}
        )
        self.assertEqual(denied.status_code, 403)
        self._join()
        too_big = self._call(
            "post",
            f"{BASE}/skillsets/import-preview",
            {"text": "a" * 20001},
        )
        self.assertEqual(too_big.status_code, 422)
        anon = self.client.post(
            f"{BASE}/skillsets/import-preview",
            json.dumps({"text": "Gunnery 5"}),
            content_type="application/json",
        )
        self.assertIn(anon.status_code, (401, 403))


class LinkTests(SkillPlanTestCase):
    def test_doctrine_links_set_and_clear(self):
        self._join()
        recommended = EveSkillset.objects.create(
            name="More", skills="Gunnery 5", total_skill_points=1
        )
        url = f"{BASE}/doctrines/{self.doctrine.pk}/skill-plans"
        response = self._call(
            "put",
            url,
            {
                "required_plan_id": self.plan.pk,
                "recommended_plan_id": recommended.pk,
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        kinds = {item["kind"]: item["plan_id"] for item in response.json()}
        self.assertEqual(
            kinds, {"required": self.plan.pk, "recommended": recommended.pk}
        )
        self.assertTrue(
            AuditEntry.objects.filter(
                user=self.user, summary__startswith="Linked skillset"
            ).exists()
        )
        response = self._call("put", url, {"required_plan_id": self.plan.pk})
        self.assertEqual(
            [item["kind"] for item in response.json()], ["required"]
        )
        self.assertTrue(
            AuditEntry.objects.filter(
                summary__startswith="Unlinked skillset"
            ).exists()
        )

    def test_same_plan_in_both_slots_refused(self):
        self._join()
        response = self._call(
            "put",
            f"{BASE}/doctrines/{self.doctrine.pk}/skill-plans",
            {
                "required_plan_id": self.plan.pk,
                "recommended_plan_id": self.plan.pk,
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_fitting_link_and_replace(self):
        self._join()
        url = f"{BASE}/fittings/{self.fitting.pk}/skill-plan"
        self.assertEqual(
            self._call("put", url, {"plan_id": self.plan.pk}).status_code, 200
        )
        other = EveSkillset.objects.create(
            name="Other", skills="Gunnery 1", total_skill_points=1
        )
        response = self._call("put", url, {"plan_id": other.pk})
        self.assertEqual(
            [item["plan_id"] for item in response.json()], [other.pk]
        )
        self.assertEqual(SkillPlanLink.objects.count(), 1)
        self.assertEqual(self._call("put", url, {"plan_id": None}).json(), [])

    def test_link_from_the_plan_side(self):
        self._join()
        response = self._call(
            "post",
            f"{BASE}/skillsets/{self.plan.pk}/links",
            {"doctrine_id": self.doctrine.pk, "kind": "recommended"},
        )
        self.assertEqual(response.status_code, 200, response.content)
        link_id = response.json()["id"]
        listed = self._call("get", f"{BASE}/skillsets").json()
        self.assertEqual(listed[0]["links"][0]["doctrine_name"], "Armor")
        gone = self._call(
            "delete", f"{BASE}/skillsets/{self.plan.pk}/links/{link_id}"
        )
        self.assertEqual(gone.status_code, 200)
        self.assertEqual(SkillPlanLink.objects.count(), 0)

    def test_link_validation(self):
        self._join()
        url = f"{BASE}/skillsets/{self.plan.pk}/links"
        both = self._call(
            "post",
            url,
            {"doctrine_id": self.doctrine.pk, "fitting_id": self.fitting.pk},
        )
        self.assertEqual(both.status_code, 400)
        neither = self._call("post", url, {})
        self.assertEqual(neither.status_code, 400)
        bad_kind = self._call(
            "post", url, {"doctrine_id": self.doctrine.pk, "kind": "x"}
        )
        self.assertEqual(bad_kind.status_code, 422)
        self.assertEqual(
            self._call("post", url, {"doctrine_id": 99999}).status_code, 404
        )
        self.assertEqual(
            self._call("post", url, {"fitting_id": 99999}).status_code, 404
        )

    def test_retired_plan_cannot_be_linked(self):
        self._join()
        self.plan.is_active = False
        self.plan.save()
        response = self._call(
            "post",
            f"{BASE}/skillsets/{self.plan.pk}/links",
            {"doctrine_id": self.doctrine.pk},
        )
        self.assertEqual(response.status_code, 400)
        response = self._call(
            "put",
            f"{BASE}/fittings/{self.fitting.pk}/skill-plan",
            {"plan_id": self.plan.pk},
        )
        self.assertEqual(response.status_code, 400)

    def test_member_without_the_feature_is_refused(self):
        link = SkillPlanLink.objects.create(
            plan=self.plan, doctrine=self.doctrine
        )
        calls = [
            ("put", f"{BASE}/doctrines/{self.doctrine.pk}/skill-plans", {}),
            ("get", f"{BASE}/doctrines/{self.doctrine.pk}/skill-plans", None),
            (
                "put",
                f"{BASE}/fittings/{self.fitting.pk}/skill-plan",
                {"plan_id": self.plan.pk},
            ),
            ("get", f"{BASE}/fittings/{self.fitting.pk}/skill-plan", None),
            (
                "post",
                f"{BASE}/skillsets/{self.plan.pk}/links",
                {"doctrine_id": self.doctrine.pk},
            ),
            (
                "delete",
                f"{BASE}/skillsets/{self.plan.pk}/links/{link.pk}",
                None,
            ),
        ]
        for method, path, body in calls:
            response = self._call(method, path, body, user=self.outsider)
            self.assertEqual(response.status_code, 403, (method, path))
        self.assertEqual(SkillPlanLink.objects.count(), 1)

    def test_unlink_scoped_to_its_plan(self):
        self._join()
        other = EveSkillset.objects.create(
            name="Other", skills="Gunnery 1", total_skill_points=1
        )
        link = SkillPlanLink.objects.create(
            plan=self.plan, doctrine=self.doctrine
        )
        response = self._call(
            "delete", f"{BASE}/skillsets/{other.pk}/links/{link.pk}"
        )
        self.assertEqual(response.status_code, 404)
        self.assertTrue(SkillPlanLink.objects.filter(pk=link.pk).exists())

    def test_database_allows_one_target_only(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            SkillPlanLink.objects.create(plan=self.plan)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SkillPlanLink.objects.create(
                plan=self.plan,
                doctrine=self.doctrine,
                fitting=self.fitting,
            )


class DeleteAndRetireTests(SkillPlanTestCase):
    def test_delete_unlinked_plan(self):
        self._join()
        response = self._call("delete", f"{BASE}/skillsets/{self.plan.pk}")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(EveSkillset.objects.filter(pk=self.plan.pk).exists())
        self.assertTrue(
            AuditEntry.objects.filter(
                summary="Deleted skillset Rifter basics"
            ).exists()
        )

    def test_delete_refused_while_linked(self):
        self._join()
        SkillPlanLink.objects.create(plan=self.plan, doctrine=self.doctrine)
        SkillPlanLink.objects.create(
            plan=self.plan, fitting=self.fitting, kind="required"
        )
        response = self._call("delete", f"{BASE}/skillsets/{self.plan.pk}")
        self.assertEqual(response.status_code, 409)
        detail = response.json()["detail"]
        self.assertIn("Armor (required)", detail)
        self.assertIn("[FL33T] Rifter (fitting)", detail)
        self.assertTrue(EveSkillset.objects.filter(pk=self.plan.pk).exists())

    def test_removed_doctrine_does_not_block_delete(self):
        self._join()
        SkillPlanLink.objects.create(plan=self.plan, doctrine=self.doctrine)
        self.doctrine.delete()
        response = self._call("delete", f"{BASE}/skillsets/{self.plan.pk}")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(EveSkillset.objects.filter(pk=self.plan.pk).exists())

    def test_delete_denied_and_missing(self):
        denied = self._call(
            "delete", f"{BASE}/skillsets/{self.plan.pk}", user=self.outsider
        )
        self.assertEqual(denied.status_code, 403)
        self.assertTrue(EveSkillset.objects.filter(pk=self.plan.pk).exists())
        self._join()
        self.assertEqual(
            self._call("delete", f"{BASE}/skillsets/99999").status_code, 404
        )

    def test_retire_and_restore(self):
        self._join()
        body = {
            "name": "Rifter basics",
            "skills": [{"name": "Gunnery", "level": 4}],
            "active": False,
        }
        response = self._call("put", f"{BASE}/skillsets/{self.plan.pk}", body)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()["active"])
        body.pop("active")
        response = self._call("put", f"{BASE}/skillsets/{self.plan.pk}", body)
        self.assertFalse(response.json()["active"])
        body["active"] = True
        response = self._call("put", f"{BASE}/skillsets/{self.plan.pk}", body)
        self.assertTrue(response.json()["active"])
        self.assertEqual(
            AuditEntry.objects.filter(
                summary__in=(
                    "Retired skillset Rifter basics",
                    "Restored skillset Rifter basics",
                )
            ).count(),
            2,
        )

    def test_name_length_is_checked(self):
        self._join()
        response = self._call(
            "post",
            f"{BASE}/skillsets",
            {
                "name": "x" * 256,
                "skills": [{"name": "Gunnery", "level": 4}],
            },
        )
        self.assertEqual(response.status_code, 400)


class PilotViewTests(SkillPlanTestCase):
    def setUp(self):
        super().setUp()
        self.char = EveCharacter.objects.create(
            character_id=9001, character_name="Flyer", user=self.user
        )
        EveCharacter.objects.create(
            character_id=9002,
            character_name="Someone Else",
            user=self.outsider,
        )
        for name, level in (("Gunnery", 4), ("Small Projectile Turret", 1)):
            EveCharacterSkill.objects.create(
                character=self.char,
                skill_id=self.skills[name].id,
                skill_name=name,
                skill_points=1,
                skill_level=level,
            )
        CapabilitySkill.objects.create(
            skill_id=self.skills["Spaceship Command"].id,
            name="Spaceship Command",
        )
        self.rs = FittingRequirementSet.objects.create(
            fitting=self.fitting,
            sde_build=1,
            rules_version=1,
            input_key="k",
            capability="dps",
        )
        CharacterFittingReadiness.objects.create(
            character=self.char,
            fitting=self.fitting,
            requirement_set=self.rs,
            unlocked=True,
            doctrine_ready=False,
            missing_required=[[self.skills["Spaceship Command"].id, 1, 3]],
        )
        SkillPlanLink.objects.create(
            plan=self.plan, doctrine=self.doctrine, kind="required"
        )

    def test_doctrine_view(self):
        response = self._call("get", f"{VIEW}/doctrines/{self.doctrine.pk}")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        plan = body["plans"][0]
        self.assertEqual(plan["kind"], "required")
        progress = plan["characters"][0]
        self.assertEqual(progress["name"], "Flyer")
        self.assertEqual(progress["progress"], 50)
        self.assertFalse(progress["ready"])
        self.assertEqual(
            progress["missing"],
            [{"name": "Small Projectile Turret", "have": 1, "need": 3}],
        )
        fit = body["fittings"][0]
        self.assertEqual(fit["name"], "[FL33T] Rifter")
        flyer = fit["characters"][0]
        self.assertTrue(flyer["rated"])
        self.assertFalse(flyer["ready"])
        self.assertEqual(
            flyer["missing"],
            [{"name": "Spaceship Command", "have": 1, "need": 3}],
        )

    def test_the_doctrine_view_knows_academy_pilots(self):
        url = f"{VIEW}/doctrines/{self.doctrine.pk}"
        self.assertFalse(self._call("get", url).json()["academy"])
        EveCorporation.objects.create(
            corporation_id=98000001, name=L3ARN_CORPORATION_NAME
        )
        self.char.corporation_id = 98000001
        self.char.save()
        set_primary_character(self.user, self.char)
        self.assertTrue(self._call("get", url).json()["academy"])

    def test_srp_shows_to_those_who_may_see_it(self):
        EveType.objects.create(
            id=self.fitting.ship_id,
            name="Rifter",
            published=True,
            eve_group=next(iter(self.skills.values())).eve_group,
        )
        ShipReimbursementProgram.objects.create(
            eve_type_id=self.fitting.ship_id
        ).amounts.create(srp_value=5_000_000)

        def amounts():
            doctrine = self._call(
                "get", f"{VIEW}/doctrines/{self.doctrine.pk}"
            ).json()
            fitting = self._call(
                "get", f"{VIEW}/fittings/{self.fitting.pk}"
            ).json()
            return doctrine["fittings"][0]["srp_amount"], fitting["srp_amount"]

        self.assertEqual((0, 0), amounts())
        add_user_permission(self.user, "view_evefleetshipreimbursement")
        self.assertEqual((5_000_000, 5_000_000), amounts())

    def test_ready_character_has_nothing_missing(self):
        CharacterFittingReadiness.objects.update(doctrine_ready=True)
        flyer = self._call("get", f"{VIEW}/fittings/{self.fitting.pk}").json()[
            "characters"
        ][0]
        self.assertTrue(flyer["ready"])
        self.assertEqual(flyer["missing"], [])

    def test_only_own_characters_are_shown(self):
        response = self._call(
            "get",
            f"{VIEW}/doctrines/{self.doctrine.pk}",
            user=self.outsider,
        )
        names = [
            c["name"] for c in response.json()["fittings"][0]["characters"]
        ]
        self.assertEqual(names, ["Someone Else"])
        row = response.json()["fittings"][0]["characters"][0]
        self.assertFalse(row["rated"])
        self.assertEqual(row["missing"], [])

    def test_fitting_view_has_its_plan(self):
        SkillPlanLink.objects.create(plan=self.plan, fitting=self.fitting)
        body = self._call("get", f"{VIEW}/fittings/{self.fitting.pk}").json()
        self.assertEqual(body["plan"]["plan_id"], self.plan.pk)

    def test_retired_plan_is_hidden_from_pilots(self):
        self.plan.is_active = False
        self.plan.save()
        body = self._call("get", f"{VIEW}/doctrines/{self.doctrine.pk}").json()
        self.assertEqual(body["plans"], [])

    def test_anonymous_and_missing(self):
        anon = self.client.get(f"{VIEW}/doctrines/{self.doctrine.pk}")
        self.assertIn(anon.status_code, (401, 403))
        anon = self.client.get(f"{VIEW}/fittings/{self.fitting.pk}")
        self.assertIn(anon.status_code, (401, 403))
        self.assertEqual(
            self._call("get", f"{VIEW}/doctrines/99999").status_code, 404
        )
        self.assertEqual(
            self._call("get", f"{VIEW}/fittings/99999").status_code, 404
        )
        self.doctrine.delete()
        self.assertEqual(
            self._call(
                "get", f"{VIEW}/doctrines/{self.doctrine.pk}"
            ).status_code,
            404,
        )

    def test_character_skillsets_endpoint_hides_retired(self):
        EveCharacterSkillset.objects.create(
            character=self.char,
            eve_skillset=self.plan,
            progress=1,
            missing_skills="[]",
        )
        url = f"/api/eveonline/characters/{self.char.character_id}/skillsets"
        self.char.token = Token.objects.create(
            user=self.user, character_id=self.char.character_id
        )
        self.char.save()
        self.assertEqual(len(self._call("get", url).json()), 1)
        self.plan.is_active = False
        self.plan.save()
        self.assertEqual(self._call("get", url).json(), [])

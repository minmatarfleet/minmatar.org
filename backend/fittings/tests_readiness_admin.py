"""Fitting and doctrine administration, proposals, history (RDY-01..06,
22, 23, 24, 30)."""

from django.contrib.auth.models import User
from django.test import Client
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import make_token
from audit.models import AuditEntry
from fittings.models import (
    ChangeRevision,
    DOCTRINE_TYPE_EXPERIMENTAL,
    DOCTRINE_TYPE_NON_STRATEGIC,
    DOCTRINE_TYPE_STRATEGIC,
    ChangeRequestStatus,
    EveDoctrine,
    EveDoctrineChangeRequest,
    EveDoctrineFitting,
    EveFitting,
    EveFittingChangeRequest,
    EveFittingModuleSubstitution,
    EveFittingRefit,
    EveFittingSkillOverride,
)
from fittings.revisions import DOCTRINE, FITTING
from groups.helpers.feature_access import clear_feature_cache
from users.helpers import add_user_permission

EFT = "[Rifter, Rifter Fit]\nDamage Control II"
NEW_EFT = "[Rifter, Rifter Fit]\nDamage Control II\nSmall Armor Repairer II"
REFIT_EFT = "[Rifter, Rifter Brawl]\nSmall Armor Repairer II"
BRAND_NEW_EFT = "[Rifter, Rifter Kite]\nDamage Control II"


def seed_types():
    ship_category, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    ship_group, _ = EveGroup.objects.get_or_create(
        id=25,
        defaults={
            "name": "Frigate",
            "published": True,
            "eve_category": ship_category,
        },
    )
    EveType.objects.get_or_create(
        id=587,
        defaults={
            "name": "Rifter",
            "published": True,
            "eve_group": ship_group,
        },
    )
    module_category, _ = EveCategory.objects.get_or_create(
        id=7, defaults={"name": "Module", "published": True}
    )
    module_group, _ = EveGroup.objects.get_or_create(
        id=60,
        defaults={
            "name": "Module",
            "published": True,
            "eve_category": module_category,
        },
    )
    for offset, name in enumerate(
        [
            "Damage Control II",
            "Small Armor Repairer II",
            "Small Shield Booster II",
        ]
    ):
        EveType.objects.get_or_create(
            id=900000 + offset,
            defaults={
                "name": name,
                "published": True,
                "eve_group": module_group,
            },
        )
    skill_category, _ = EveCategory.objects.get_or_create(
        id=16, defaults={"name": "Skill", "published": True}
    )
    skill_group, _ = EveGroup.objects.get_or_create(
        id=255,
        defaults={
            "name": "Gunnery",
            "published": True,
            "eve_category": skill_category,
        },
    )
    EveType.objects.get_or_create(
        id=3300,
        defaults={
            "name": "Gunnery",
            "published": True,
            "eve_group": skill_group,
        },
    )


class ReadinessBase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        seed_types()
        self.dc = EveType.objects.get(name="Damage Control II")
        self.sar = EveType.objects.get(name="Small Armor Repairer II")
        self.ssb = EveType.objects.get(name="Small Shield Booster II")
        self.fitting = EveFitting.objects.create(
            name="Rifter Fit", eft_format=EFT, ship_id=587, description="old"
        )
        self.proposer = self.user_with(
            "proposer",
            "change_doctrine_non_strategic",
            "change_doctrine_fitting_non_strategic",
        )
        self.superuser = User.objects.create(
            username="root", is_superuser=True
        )
        self.admin = self.user_with("admin", "change_evefitting")
        self.nobody = User.objects.create(username="nobody")

    def user_with(self, name, *codenames):
        user = User.objects.create(username=name)
        for codename in codenames:
            add_user_permission(user, codename)
        clear_feature_cache()
        return user

    def auth(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}

    def post(self, path, body=None, user=None):
        return self.client.post(
            f"/api/{path}",
            body or {},
            content_type="application/json",
            **(self.auth(user) if user else {}),
        )

    def put(self, path, body, user=None):
        return self.client.put(
            f"/api/{path}",
            body,
            content_type="application/json",
            **(self.auth(user) if user else {}),
        )

    def get(self, path, user=None):
        return self.client.get(
            f"/api/{path}", **(self.auth(user) if user else {})
        )


class FittingAdminTests(ReadinessBase):
    def body(self, **overrides):
        body = {"eft_format": BRAND_NEW_EFT, "description": "kiter"}
        body.update(overrides)
        return body

    def test_non_admin_cannot_use_admin_endpoints(self):
        fid = self.fitting.pk
        calls = [
            ("post", "fittings/admin", self.body()),
            ("get", f"fittings/{fid}/admin", None),
            ("put", f"fittings/{fid}/admin", self.body()),
            ("post", f"fittings/{fid}/admin/retire", {}),
            ("post", f"fittings/{fid}/admin/restore", {}),
            (
                "put",
                f"fittings/{fid}/skill-overrides",
                {"overrides": []},
            ),
            ("get", "fittings/admin/retired", None),
        ]
        for user in (None, self.nobody, self.proposer):
            for method, path, body in calls:
                with self.subTest(user=user, path=path, method=method):
                    args = (path,) if method == "get" else (path, body)
                    response = getattr(self, method)(*args, user=user)
                    self.assertEqual(
                        401 if user is None else 403, response.status_code
                    )
        self.assertEqual(1, EveFitting.objects.count())

    def test_admin_creates_a_fitting_with_refits_substitutions_and_pod(self):
        response = self.post(
            "fittings/admin",
            self.body(
                name="Rifter Kite Mk2",
                tags=["nullsec"],
                minimum_pod="Implant A",
                refits=[{"eft_format": REFIT_EFT, "description": "brawl"}],
                substitutions=[
                    {
                        "preferred_module_id": self.sar.id,
                        "substitute_module_id": self.ssb.id,
                        "notes": "ok",
                    }
                ],
            ),
            user=self.admin,
        )
        self.assertEqual(200, response.status_code, response.content)
        data = response.json()
        self.assertEqual("Rifter Kite Mk2", data["name"])
        self.assertEqual(587, data["ship_id"])
        self.assertEqual(["nullsec"], data["tags"])
        self.assertEqual(["Rifter Brawl"], [r["name"] for r in data["refits"]])
        self.assertEqual(1, len(data["substitutions"]))
        fitting = EveFitting.objects.get(pk=data["id"])
        self.assertTrue(
            fitting.eft_format.startswith("[Rifter, Rifter Kite Mk2]")
        )
        self.assertTrue(
            AuditEntry.objects.filter(
                user=self.admin, summary__startswith="Created fitting"
            ).exists()
        )

    def test_a_structure_fit_can_be_created_and_proposed(self):
        category, _ = EveCategory.objects.get_or_create(
            id=65, defaults={"name": "Structure", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=1657,
            defaults={
                "name": "Citadel",
                "published": True,
                "eve_category": category,
            },
        )
        EveType.objects.create(
            id=35833, name="Fortizar", published=True, eve_group=group
        )

        created = self.post(
            "fittings/admin",
            self.body(eft_format="[Fortizar, Home]\nDamage Control II"),
            user=self.admin,
        )
        proposed = self.post(
            "fittings/proposals",
            {"eft_format": "[Fortizar, Staging]\nDamage Control II"},
            user=self.proposer,
        )

        self.assertEqual(200, created.status_code, created.content)
        self.assertEqual(35833, created.json()["ship_id"])
        self.assertEqual(200, proposed.status_code, proposed.content)

    def test_a_module_is_not_a_hull(self):
        response = self.post(
            "fittings/admin",
            self.body(eft_format="[Damage Control II, X]"),
            user=self.admin,
        )

        self.assertEqual(400, response.status_code, response.content)
        self.assertIn("Unknown ship or structure", response.json()["detail"])

    def test_superuser_may_create(self):
        response = self.post(
            "fittings/admin", self.body(), user=self.superuser
        )
        self.assertEqual(200, response.status_code, response.content)

    def test_create_validation(self):
        cases = [
            (self.body(eft_format=""), "EFT is required"),
            (self.body(eft_format="[Rifter]"), "must include a fitting name"),
            (
                self.body(eft_format="[Nope Ship, X]\nDamage Control II"),
                "Unknown ship or structure",
            ),
            (
                self.body(eft_format="[Rifter, X]\nMade Up Module"),
                "Unknown items",
            ),
            (self.body(eft_format=EFT), "already exists"),
            (self.body(tags=["bogus"]), "invalid fitting tag"),
            (
                self.body(
                    refits=[
                        {"eft_format": "[Merlin, Other]\nDamage Control II"}
                    ]
                ),
                None,
            ),
        ]
        for body, text in cases:
            with self.subTest(text=text):
                response = self.post("fittings/admin", body, user=self.admin)
                self.assertIn(response.status_code, (400, 422))
                if text and response.status_code == 400:
                    self.assertIn(text, response.json()["detail"])
        self.assertEqual(1, EveFitting.objects.count())

    def test_overlong_input_is_refused_by_the_schema(self):
        response = self.post(
            "fittings/admin",
            self.body(description="x" * 6000),
            user=self.admin,
        )
        self.assertEqual(422, response.status_code)

    def test_failed_create_rolls_back(self):
        response = self.post(
            "fittings/admin",
            self.body(
                substitutions=[
                    {
                        "preferred_module_id": 1,
                        "substitute_module_id": self.ssb.id,
                    }
                ]
            ),
            user=self.admin,
        )
        self.assertEqual(400, response.status_code)
        self.assertEqual(1, EveFitting.objects.count())

    def test_admin_edits_and_versions_history(self):
        response = self.put(
            f"fittings/{self.fitting.pk}/admin",
            {"eft_format": NEW_EFT, "description": "new", "tags": ["nullsec"]},
            user=self.admin,
        )
        self.assertEqual(200, response.status_code, response.content)
        self.fitting.refresh_from_db()
        self.assertEqual(NEW_EFT, self.fitting.eft_format)
        self.assertEqual(1, self.fitting.version_history.count())
        self.assertEqual(["nullsec"], self.fitting.tag_slugs())

    def test_edit_must_keep_the_hull(self):
        response = self.put(
            f"fittings/{self.fitting.pk}/admin",
            {"eft_format": "[Merlin, Rifter Fit]\nDamage Control II"},
            user=self.admin,
        )
        self.assertEqual(400, response.status_code)

    def test_edit_marks_refits_for_review_and_replaces_lists(self):
        EveFittingRefit.objects.create(
            base_fitting=self.fitting,
            name="Rifter Brawl",
            eft_format=REFIT_EFT,
        )
        response = self.put(
            f"fittings/{self.fitting.pk}/admin",
            {"eft_format": NEW_EFT, "refits": []},
            user=self.admin,
        )
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual(0, self.fitting.refits.count())

    def test_retire_and_restore_never_hard_deletes(self):
        retire = self.post(
            f"fittings/{self.fitting.pk}/admin/retire", user=self.admin
        )
        self.assertEqual(200, retire.status_code)
        self.assertTrue(retire.json()["retired"])
        self.assertFalse(
            EveFitting.objects.filter(pk=self.fitting.pk).exists()
        )
        self.assertTrue(
            EveFitting.all_objects.filter(pk=self.fitting.pk).exists()
        )
        listed = self.get("fittings/admin/retired", user=self.admin).json()
        self.assertEqual([self.fitting.pk], [row["id"] for row in listed])
        restore = self.post(
            f"fittings/{self.fitting.pk}/admin/restore", user=self.admin
        )
        self.assertEqual(200, restore.status_code)
        self.assertFalse(restore.json()["retired"])
        self.assertTrue(EveFitting.objects.filter(pk=self.fitting.pk).exists())

    def test_restore_refuses_a_name_now_taken(self):
        self.fitting.delete()
        EveFitting.objects.create(
            name="Rifter Fit", eft_format=EFT, ship_id=587, description=""
        )
        response = self.post(
            f"fittings/{self.fitting.pk}/admin/restore", user=self.admin
        )
        self.assertEqual(400, response.status_code)

    def test_a_pending_proposal_is_not_visible_or_restorable_by_admins(self):
        proposed = self.post(
            "fittings/proposals",
            {"eft_format": BRAND_NEW_EFT, "description": "x"},
            user=self.proposer,
        )
        self.assertEqual(200, proposed.status_code, proposed.content)
        placeholder = EveFitting.all_objects.get(name="Rifter Kite")
        self.assertIsNotNone(placeholder.deleted)
        for method, path in (
            ("get", f"fittings/{placeholder.pk}/admin"),
            ("post", f"fittings/{placeholder.pk}/admin/restore"),
        ):
            response = getattr(self, method)(path, user=self.admin)
            self.assertIn(response.status_code, (400, 404))
        self.assertEqual(
            [], self.get("fittings/admin/retired", user=self.admin).json()
        )
        self.assertEqual(
            404, self.get(f"fittings/{placeholder.pk}").status_code
        )

    def test_skill_overrides(self):
        body = {
            "overrides": [
                {
                    "skill_id": 3300,
                    "action": "set_level",
                    "tier": "core",
                    "level": 4,
                    "note": "needs it",
                }
            ],
            "capability": "DPS",
        }
        response = self.put(
            f"fittings/{self.fitting.pk}/skill-overrides",
            body,
            user=self.admin,
        )
        self.assertEqual(200, response.status_code, response.content)
        row = EveFittingSkillOverride.objects.get(fitting=self.fitting)
        self.assertEqual((4, self.admin), (row.level, row.updated_by))
        self.fitting.refresh_from_db()
        self.assertEqual("DPS", self.fitting.capability)
        self.assertEqual(1, self.fitting.version_history.count())

    def test_skill_override_validation(self):
        path = f"fittings/{self.fitting.pk}/skill-overrides"
        for body in (
            {"overrides": [{"skill_id": 3300, "level": 0}]},
            {"overrides": [{"skill_id": 999999, "level": 3}]},
            {"overrides": [{"skill_id": 3300, "level": 3, "tier": "x"}]},
            {"overrides": [], "capability": "Bogus"},
            {
                "overrides": [
                    {"skill_id": 3300, "level": 3},
                    {"skill_id": 3300, "level": 4},
                ]
            },
        ):
            with self.subTest(body=body):
                response = self.put(path, body, user=self.admin)
                self.assertIn(response.status_code, (400, 422))
        self.assertEqual(0, EveFittingSkillOverride.objects.count())


class DoctrineAdminTests(ReadinessBase):
    def setUp(self):
        super().setUp()
        self.doctrine = EveDoctrine.objects.create(
            name="Strat", type=DOCTRINE_TYPE_STRATEGIC, description="d"
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=self.fitting, role="primary"
        )

    def body(self, **overrides):
        body = {
            "name": "New Doc",
            "type": DOCTRINE_TYPE_NON_STRATEGIC,
            "description": "x",
            "composition": {"primary": [self.fitting.pk]},
        }
        body.update(overrides)
        return body

    def test_non_admin_cannot_use_admin_endpoints(self):
        did = self.doctrine.pk
        calls = [
            ("post", "doctrines/admin", self.body()),
            ("put", f"doctrines/{did}/admin", self.body()),
            (
                "post",
                f"doctrines/{did}/admin/protection",
                {"type": DOCTRINE_TYPE_EXPERIMENTAL},
            ),
            ("post", f"doctrines/{did}/admin/retire", {}),
            ("post", f"doctrines/{did}/admin/restore", {}),
            ("get", "doctrines/admin/retired", None),
        ]
        for user in (None, self.nobody, self.proposer):
            for method, path, body in calls:
                with self.subTest(user=user, path=path):
                    args = (path,) if method == "get" else (path, body)
                    response = getattr(self, method)(*args, user=user)
                    self.assertEqual(
                        401 if user is None else 403, response.status_code
                    )
        self.doctrine.refresh_from_db()
        self.assertEqual(DOCTRINE_TYPE_STRATEGIC, self.doctrine.type)

    def test_admin_creates_edits_and_sets_protection(self):
        created = self.post("doctrines/admin", self.body(), user=self.admin)
        self.assertEqual(200, created.status_code, created.content)
        did = created.json()["id"]
        self.assertEqual(
            [self.fitting.pk],
            [f["id"] for f in created.json()["primary_fittings"]],
        )
        edited = self.put(
            f"doctrines/{did}/admin",
            self.body(
                description="y", composition={"support": [self.fitting.pk]}
            ),
            user=self.admin,
        )
        self.assertEqual(200, edited.status_code, edited.content)
        self.assertEqual("y", edited.json()["description"])
        self.assertEqual([], edited.json()["primary_fittings"])
        level = self.post(
            f"doctrines/{did}/admin/protection",
            {"type": DOCTRINE_TYPE_STRATEGIC},
            user=self.admin,
        )
        self.assertEqual(200, level.status_code)
        self.assertEqual(DOCTRINE_TYPE_STRATEGIC, level.json()["type"])
        same = self.post(
            f"doctrines/{did}/admin/protection",
            {"type": DOCTRINE_TYPE_STRATEGIC},
            user=self.admin,
        )
        self.assertEqual(400, same.status_code)
        self.assertEqual(
            3,
            AuditEntry.objects.filter(
                user=self.admin, summary__icontains="doctrine New Doc"
            ).count(),
        )

    def test_doctrine_validation(self):
        for body in (
            self.body(name=" "),
            self.body(type="bogus"),
            self.body(name="Strat"),
            self.body(composition={"primary": [999999]}),
            self.body(name="x" * 300),
        ):
            with self.subTest(body=body):
                response = self.post("doctrines/admin", body, user=self.admin)
                self.assertIn(response.status_code, (400, 422))
        self.assertEqual(1, EveDoctrine.objects.count())

    def test_retire_and_restore_a_doctrine(self):
        retire = self.post(
            f"doctrines/{self.doctrine.pk}/admin/retire", user=self.admin
        )
        self.assertEqual(200, retire.status_code, retire.content)
        self.assertTrue(retire.json()["retired"])
        self.assertTrue(
            EveDoctrine.all_objects.filter(pk=self.doctrine.pk).exists()
        )
        again = self.post(
            f"doctrines/{self.doctrine.pk}/admin/retire", user=self.admin
        )
        self.assertEqual(400, again.status_code)
        listed = self.get("doctrines/admin/retired", user=self.admin).json()
        self.assertEqual([self.doctrine.pk], [r["id"] for r in listed])
        restore = self.post(
            f"doctrines/{self.doctrine.pk}/admin/restore", user=self.admin
        )
        self.assertEqual(200, restore.status_code)
        self.assertFalse(restore.json()["retired"])

    def test_a_proposed_doctrine_is_not_public(self):
        proposed = self.post(
            "doctrines/proposals", self.body(), user=self.proposer
        )
        self.assertEqual(200, proposed.status_code, proposed.content)
        placeholder = EveDoctrine.all_objects.get(name="New Doc")
        self.assertEqual(
            404, self.get(f"doctrines/{placeholder.pk}").status_code
        )
        self.assertEqual(
            404,
            self.post(
                f"doctrines/{placeholder.pk}/admin/restore", user=self.admin
            ).status_code,
        )
        names = [d["name"] for d in self.get("doctrines/").json()]
        self.assertNotIn("New Doc", names)


class ProposalTests(ReadinessBase):
    def setUp(self):
        super().setUp()
        self.approver = self.user_with(
            "approver",
            "approve_doctrine_non_strategic",
            "approve_doctrine_fitting_non_strategic",
            "change_doctrine_non_strategic",
        )

    def review(self, kind, request_id, action, user, note=""):
        return self.post(
            f"change-requests/{kind}/{request_id}/review",
            {"action": action, "review_note": note},
            user=user,
        )

    def test_proposals_need_the_propose_right(self):
        paths = [
            ("fittings/proposals", {"eft_format": BRAND_NEW_EFT}),
            (f"fittings/{self.fitting.pk}/retire-proposals", {}),
            (
                f"fittings/{self.fitting.pk}/refit-proposals",
                {"action": "create", "eft_format": REFIT_EFT},
            ),
            (
                f"fittings/{self.fitting.pk}/substitution-proposals",
                {
                    "action": "add",
                    "preferred_module_id": self.sar.id,
                    "substitute_module_id": self.ssb.id,
                },
            ),
            ("doctrines/proposals", {"name": "D", "type": "strategic"}),
        ]
        for user in (None, self.nobody):
            for path, body in paths:
                with self.subTest(user=user, path=path):
                    response = self.post(path, body, user=user)
                    self.assertEqual(
                        401 if user is None else 403, response.status_code
                    )
        self.assertEqual(0, EveFittingChangeRequest.objects.count())
        self.assertEqual(1, EveFitting.all_objects.count())

    def test_new_fitting_proposal_goes_live_only_on_approval(self):
        response = self.post(
            "fittings/proposals",
            {
                "eft_format": BRAND_NEW_EFT,
                "name": "Rifter Kite 2",
                "description": "kite",
                "tags": ["nullsec"],
                "note": "we need it",
            },
            user=self.proposer,
        )
        self.assertEqual(200, response.status_code, response.content)
        request = response.json()["request"]
        self.assertEqual("create fitting"[:6], "create")
        self.assertEqual("fitting_create", request["change_kind"])
        self.assertEqual("we need it", request["submit_note"])
        self.assertTrue(request["diffs"])
        self.assertFalse(
            EveFitting.objects.filter(name="Rifter Kite 2").exists()
        )

        denied = self.review(
            "fitting", request["id"], "approve", self.proposer
        )
        self.assertEqual(403, denied.status_code)
        approved = self.review(
            "fitting", request["id"], "approve", self.approver
        )
        self.assertEqual(200, approved.status_code, approved.content)
        fitting = EveFitting.objects.get(name="Rifter Kite 2")
        self.assertEqual(["nullsec"], fitting.tag_slugs())
        self.assertEqual(587, fitting.ship_id)

    def test_new_fitting_preview_stores_nothing(self):
        response = self.post(
            "fittings/proposals",
            {"eft_format": BRAND_NEW_EFT, "preview": True},
            user=self.proposer,
        )
        self.assertEqual(200, response.status_code)
        self.assertTrue(response.json()["diffs"])
        self.assertEqual(1, EveFitting.all_objects.count())

    def test_new_fitting_validation(self):
        for body in (
            {"eft_format": EFT},
            {"eft_format": "[Rifter, Z]\nMade Up"},
            {"eft_format": "[Ghost, Z]\nDamage Control II"},
            {"eft_format": BRAND_NEW_EFT, "tags": ["bogus"]},
        ):
            with self.subTest(body=body):
                response = self.post(
                    "fittings/proposals", body, user=self.proposer
                )
                self.assertEqual(400, response.status_code)
        self.assertEqual(1, EveFitting.all_objects.count())

    def test_approval_refuses_a_name_taken_in_the_meantime(self):
        request = self.post(
            "fittings/proposals",
            {"eft_format": BRAND_NEW_EFT},
            user=self.proposer,
        ).json()["request"]
        EveFitting.objects.create(
            name="Rifter Kite",
            eft_format=BRAND_NEW_EFT,
            ship_id=587,
            description="",
        )
        response = self.review(
            "fitting", request["id"], "approve", self.approver
        )
        self.assertEqual(409, response.status_code)

    def test_new_doctrine_proposal_is_always_reviewed_and_tiered(self):
        for doctrine_type, name in (
            (DOCTRINE_TYPE_EXPERIMENTAL, "Exp"),
            (DOCTRINE_TYPE_STRATEGIC, "Strat New"),
        ):
            response = self.post(
                "doctrines/proposals",
                {
                    "name": name,
                    "type": doctrine_type,
                    "description": "d",
                    "composition": {"primary": [self.fitting.pk]},
                },
                user=self.user_with(
                    f"p-{name}",
                    "change_doctrine_non_strategic",
                    "change_doctrine_strategic",
                ),
            )
            self.assertEqual(200, response.status_code, response.content)
        exp, strat = (
            EveDoctrineChangeRequest.objects.get(doctrine__name="Exp"),
            EveDoctrineChangeRequest.objects.get(doctrine__name="Strat New"),
        )
        self.assertEqual("non_strategic", exp.tier)
        self.assertEqual("strategic", strat.tier)
        self.assertFalse(EveDoctrine.objects.filter(name="Exp").exists())

        # An approver below the doctrine's protection level is refused.
        denied = self.review("doctrine", strat.pk, "approve", self.approver)
        self.assertEqual(403, denied.status_code)
        self.assertFalse(EveDoctrine.objects.filter(name="Strat New").exists())
        ok = self.review("doctrine", exp.pk, "approve", self.approver)
        self.assertEqual(200, ok.status_code, ok.content)
        doctrine = EveDoctrine.objects.get(name="Exp")
        self.assertEqual(
            [self.fitting.pk],
            list(
                doctrine.evedoctrinefitting_set.values_list(
                    "fitting_id", flat=True
                )
            ),
        )
        strategic_approver = self.user_with(
            "strat-approver", "approve_doctrine_strategic"
        )
        ok = self.review("doctrine", strat.pk, "approve", strategic_approver)
        self.assertEqual(200, ok.status_code, ok.content)
        self.assertTrue(EveDoctrine.objects.filter(name="Strat New").exists())

    def test_doctrine_proposal_validation(self):
        for body in (
            {"name": "", "type": "strategic"},
            {"name": "Z", "type": "bogus"},
            {
                "name": "Z",
                "type": "strategic",
                "composition": {"primary": [9999]},
            },
        ):
            response = self.post(
                "doctrines/proposals", body, user=self.proposer
            )
            self.assertEqual(400, response.status_code)
        self.assertEqual(0, EveDoctrine.all_objects.count())

    def test_retire_proposals(self):
        doctrine = EveDoctrine.objects.create(
            name="Doc", type=DOCTRINE_TYPE_NON_STRATEGIC, description=""
        )
        retire_fitting = self.post(
            f"fittings/{self.fitting.pk}/retire-proposals",
            {"note": "obsolete"},
            user=self.proposer,
        )
        self.assertEqual(
            200, retire_fitting.status_code, retire_fitting.content
        )
        self.assertTrue(EveFitting.objects.filter(pk=self.fitting.pk).exists())
        retire_doctrine = self.post(
            f"doctrines/{doctrine.pk}/retire-proposals",
            {},
            user=self.proposer,
        )
        self.assertEqual(
            200, retire_doctrine.status_code, retire_doctrine.content
        )
        self.assertTrue(EveDoctrine.objects.filter(pk=doctrine.pk).exists())
        again = self.post(
            f"doctrines/{doctrine.pk}/retire-proposals",
            {},
            user=self.proposer,
        )
        self.assertEqual(409, again.status_code)

        approved = self.review(
            "doctrine",
            retire_doctrine.json()["request"]["id"],
            "approve",
            self.approver,
        )
        self.assertEqual(200, approved.status_code, approved.content)
        self.assertFalse(EveDoctrine.objects.filter(pk=doctrine.pk).exists())
        self.assertTrue(
            EveDoctrine.all_objects.filter(pk=doctrine.pk).exists()
        )
        approved = self.review(
            "fitting",
            retire_fitting.json()["request"]["id"],
            "approve",
            self.approver,
        )
        self.assertEqual(200, approved.status_code, approved.content)
        self.assertFalse(
            EveFitting.objects.filter(pk=self.fitting.pk).exists()
        )

    def test_retire_a_strategic_doctrine_needs_a_strategic_approver(self):
        doctrine = EveDoctrine.objects.create(
            name="Strat", type=DOCTRINE_TYPE_STRATEGIC, description=""
        )
        proposer = self.user_with("p2", "change_doctrine_non_strategic")
        denied = self.post(
            f"doctrines/{doctrine.pk}/retire-proposals", {}, user=proposer
        )
        self.assertEqual(403, denied.status_code)
        proposer = self.user_with("p3", "change_doctrine_strategic")
        made = self.post(
            f"doctrines/{doctrine.pk}/retire-proposals", {}, user=proposer
        )
        self.assertEqual(200, made.status_code, made.content)
        denied = self.review(
            "doctrine", made.json()["request"]["id"], "approve", self.approver
        )
        self.assertEqual(403, denied.status_code)

    def test_refit_proposals_create_update_delete(self):
        path = f"fittings/{self.fitting.pk}/refit-proposals"
        created = self.post(
            path,
            {"action": "create", "eft_format": REFIT_EFT, "description": "b"},
            user=self.proposer,
        )
        self.assertEqual(200, created.status_code, created.content)
        self.assertEqual(
            "refit_create", created.json()["request"]["change_kind"]
        )
        self.assertTrue(created.json()["request"]["diffs"])
        self.assertEqual(0, self.fitting.refits.count())
        approved = self.review(
            "fitting",
            created.json()["request"]["id"],
            "approve",
            self.approver,
        )
        self.assertEqual(200, approved.status_code, approved.content)
        refit = self.fitting.refits.get()

        update = self.post(
            path,
            {
                "action": "update",
                "refit_id": refit.pk,
                "eft_format": REFIT_EFT + "\nDamage Control II",
            },
            user=self.proposer,
        )
        self.assertEqual(200, update.status_code, update.content)
        self.review(
            "fitting", update.json()["request"]["id"], "approve", self.approver
        )
        refit.refresh_from_db()
        self.assertIn("Damage Control II", refit.eft_format)

        delete = self.post(
            path,
            {"action": "delete", "refit_id": refit.pk},
            user=self.proposer,
        )
        self.assertEqual(200, delete.status_code, delete.content)
        self.review(
            "fitting", delete.json()["request"]["id"], "approve", self.approver
        )
        self.assertEqual(0, self.fitting.refits.count())

    def test_refit_proposal_validation(self):
        path = f"fittings/{self.fitting.pk}/refit-proposals"
        other = EveFitting.objects.create(
            name="Other",
            eft_format="[Rifter, Other]",
            ship_id=587,
            description="",
        )
        foreign = EveFittingRefit.objects.create(
            base_fitting=other, name="Rifter Brawl", eft_format=REFIT_EFT
        )
        for body in (
            {
                "action": "create",
                "eft_format": "[Merlin, M]\nDamage Control II",
            },
            {"action": "create", "eft_format": "[Rifter, R]\nMade Up"},
            {"action": "create", "eft_format": ""},
            {
                "action": "update",
                "refit_id": foreign.pk,
                "eft_format": REFIT_EFT,
            },
            {"action": "delete", "refit_id": foreign.pk},
            {"action": "delete"},
        ):
            with self.subTest(body=body):
                response = self.post(path, body, user=self.proposer)
                self.assertEqual(400, response.status_code)
        self.assertEqual(0, EveFittingChangeRequest.objects.count())

    def test_substitution_proposals(self):
        path = f"fittings/{self.fitting.pk}/substitution-proposals"
        body = {
            "action": "add",
            "preferred_module_id": self.sar.id,
            "substitute_module_id": self.ssb.id,
            "notes": "fine",
        }
        made = self.post(path, body, user=self.proposer)
        self.assertEqual(200, made.status_code, made.content)
        self.assertTrue(made.json()["request"]["diffs"])
        self.assertEqual(0, EveFittingModuleSubstitution.objects.count())
        self.assertEqual(
            200,
            self.review(
                "fitting",
                made.json()["request"]["id"],
                "approve",
                self.approver,
            ).status_code,
        )
        sub = EveFittingModuleSubstitution.objects.get()
        self.assertEqual("fine", sub.notes)
        self.assertEqual(
            400, self.post(path, body, user=self.proposer).status_code
        )
        removed = self.post(
            path, {**body, "action": "remove"}, user=self.proposer
        )
        self.assertEqual(200, removed.status_code, removed.content)
        self.review(
            "fitting",
            removed.json()["request"]["id"],
            "approve",
            self.approver,
        )
        self.assertEqual(0, EveFittingModuleSubstitution.objects.count())

    def test_substitution_validation(self):
        path = f"fittings/{self.fitting.pk}/substitution-proposals"
        for body in (
            {
                "action": "add",
                "preferred_module_id": self.sar.id,
                "substitute_module_id": self.sar.id,
            },
            {
                "action": "add",
                "preferred_module_id": 1,
                "substitute_module_id": self.sar.id,
            },
            {
                "action": "remove",
                "preferred_module_id": self.sar.id,
                "substitute_module_id": self.ssb.id,
            },
        ):
            with self.subTest(body=body):
                self.assertEqual(
                    400, self.post(path, body, user=self.proposer).status_code
                )

    def test_my_proposals_and_withdraw(self):
        mine = self.post(
            "fittings/proposals",
            {"eft_format": BRAND_NEW_EFT},
            user=self.proposer,
        ).json()["request"]
        other = self.user_with(
            "other", "change_doctrine_fitting_non_strategic"
        )
        theirs = self.post(
            f"fittings/{self.fitting.pk}/retire-proposals", {}, user=other
        ).json()["request"]

        listing = self.get("change-requests/mine", user=self.proposer)
        self.assertEqual(200, listing.status_code)
        self.assertEqual([mine["id"]], [r["id"] for r in listing.json()])
        self.assertEqual("pending", listing.json()[0]["status"])
        self.assertEqual(401, self.get("change-requests/mine").status_code)
        self.assertEqual(
            403, self.get("change-requests/mine", user=self.nobody).status_code
        )

        # Someone else's proposal, even for an approver: owner only.
        for user in (self.proposer, self.approver):
            denied = self.post(
                f"change-requests/fitting/{theirs['id']}/withdraw", user=user
            )
            self.assertEqual(403, denied.status_code)
        self.assertEqual(
            ChangeRequestStatus.PENDING,
            EveFittingChangeRequest.objects.get(pk=theirs["id"]).status,
        )
        anonymous = self.post(f"change-requests/fitting/{mine['id']}/withdraw")
        self.assertEqual(401, anonymous.status_code)
        missing = self.post(
            "change-requests/fitting/99999/withdraw", user=self.proposer
        )
        self.assertEqual(404, missing.status_code)

        withdrawn = self.post(
            f"change-requests/fitting/{mine['id']}/withdraw",
            user=self.proposer,
        )
        self.assertEqual(200, withdrawn.status_code, withdrawn.content)
        self.assertEqual("cancelled", withdrawn.json()["status"])
        again = self.post(
            f"change-requests/fitting/{mine['id']}/withdraw",
            user=self.proposer,
        )
        self.assertEqual(409, again.status_code)
        listing = self.get("change-requests/mine", user=self.proposer).json()
        self.assertEqual(["cancelled"], [r["status"] for r in listing])
        approve = self.review("fitting", mine["id"], "approve", self.approver)
        self.assertEqual(409, approve.status_code)

    def test_withdraw_a_doctrine_proposal(self):
        made = self.post(
            "doctrines/proposals",
            {"name": "Z", "type": "non_strategic", "description": ""},
            user=self.proposer,
        ).json()["request"]
        done = self.post(
            f"change-requests/doctrine/{made['id']}/withdraw",
            user=self.proposer,
        )
        self.assertEqual(200, done.status_code, done.content)
        self.assertEqual(
            400,
            self.post(
                "change-requests/bogus/1/withdraw", user=self.proposer
            ).status_code,
        )


class HistoryTests(ReadinessBase):
    def setUp(self):
        super().setUp()
        self.fitting.eft_format = NEW_EFT
        self.fitting.description = "newer"
        self.fitting.save()
        self.doctrine = EveDoctrine.objects.create(
            name="Doc", type=DOCTRINE_TYPE_NON_STRATEGIC, description="one"
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=self.fitting, role="primary"
        )
        self.doctrine.description = "two"
        self.doctrine.save()
        self.approver = self.user_with(
            "approver",
            "approve_doctrine_non_strategic",
            "approve_doctrine_fitting_non_strategic",
        )

    @staticmethod
    def first_version(kind, row):
        return ChangeRevision.objects.get(
            kind=kind, object_id=row.pk, number=1
        )

    def test_history_lists_versions_with_diffs(self):
        fitting_history = self.get(
            f"fittings/{self.fitting.pk}/history", user=self.proposer
        )
        self.assertEqual(
            200, fitting_history.status_code, fitting_history.content
        )
        newest, first = fitting_history.json()
        self.assertEqual([], newest["diffs"])
        self.assertEqual(
            ["EFT", "description"], [d["label"] for d in newest["changes"]]
        )
        self.assertEqual([], first["changes"])
        self.assertTrue(first["diffs"])
        doctrine_history = self.get(
            f"doctrines/{self.doctrine.pk}/history", user=self.admin
        )
        self.assertEqual(3, len(doctrine_history.json()))
        for path in (
            f"fittings/{self.fitting.pk}/history",
            f"doctrines/{self.doctrine.pk}/history",
        ):
            self.assertEqual(401, self.get(path).status_code)
            self.assertEqual(403, self.get(path, user=self.nobody).status_code)

    def test_admin_restore_applies_directly_as_a_new_version(self):
        row = self.first_version(FITTING, self.fitting)
        response = self.post(
            f"fittings/{self.fitting.pk}/history/{row.pk}/restore",
            user=self.admin,
        )
        self.assertEqual(200, response.status_code, response.content)
        self.assertTrue(response.json()["applied"])
        self.fitting.refresh_from_db()
        self.assertEqual(EFT, self.fitting.eft_format)
        self.assertEqual("old", self.fitting.description)
        self.assertEqual(2, self.fitting.version_history.count())
        self.assertTrue(
            AuditEntry.objects.filter(
                summary__startswith="Restored fitting"
            ).exists()
        )
        nothing = self.post(
            f"fittings/{self.fitting.pk}/history/{row.pk}/restore",
            user=self.admin,
        )
        self.assertEqual(400, nothing.status_code)

    def test_member_restore_becomes_a_change_request(self):
        row = self.first_version(FITTING, self.fitting)
        response = self.post(
            f"fittings/{self.fitting.pk}/history/{row.pk}/restore",
            user=self.proposer,
        )
        self.assertEqual(200, response.status_code, response.content)
        self.assertFalse(response.json()["applied"])
        self.fitting.refresh_from_db()
        self.assertEqual(NEW_EFT, self.fitting.eft_format)
        request = response.json()["request"]
        self.assertEqual("pending", request["status"])
        approved = self.post(
            f"change-requests/fitting/{request['id']}/review",
            {"action": "approve"},
            user=self.approver,
        )
        self.assertEqual(200, approved.status_code, approved.content)
        self.fitting.refresh_from_db()
        self.assertEqual(EFT, self.fitting.eft_format)

    def test_restore_denied_cases(self):
        row = self.first_version(FITTING, self.fitting)
        path = f"fittings/{self.fitting.pk}/history/{row.pk}/restore"
        self.assertEqual(401, self.post(path).status_code)
        self.assertEqual(403, self.post(path, user=self.nobody).status_code)
        other = EveFitting.objects.create(
            name="Other",
            eft_format="[Rifter, Other]",
            ship_id=587,
            description="",
        )
        wrong = self.post(
            f"fittings/{other.pk}/history/{row.pk}/restore", user=self.admin
        )
        self.assertEqual(404, wrong.status_code)

    def test_doctrine_restore_admin_and_member(self):
        row = self.first_version(DOCTRINE, self.doctrine)
        path = f"doctrines/{self.doctrine.pk}/history/{row.pk}/restore"
        member = self.post(path, user=self.proposer)
        self.assertEqual(200, member.status_code, member.content)
        self.assertFalse(member.json()["applied"])
        self.doctrine.refresh_from_db()
        self.assertEqual("two", self.doctrine.description)
        self.assertEqual(
            200,
            self.post(
                f"change-requests/doctrine/{member.json()['request']['id']}/withdraw",
                user=self.proposer,
            ).status_code,
        )
        admin = self.post(path, user=self.admin)
        self.assertEqual(200, admin.status_code, admin.content)
        self.assertTrue(admin.json()["applied"])
        self.doctrine.refresh_from_db()
        self.assertEqual("one", self.doctrine.description)
        self.assertEqual(401, self.post(path).status_code)
        self.assertEqual(403, self.post(path, user=self.nobody).status_code)

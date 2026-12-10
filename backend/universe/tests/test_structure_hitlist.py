"""Universe: the structure hitlist and the condition scouts observed."""

from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from intel.models import IntelTask, IntelTaskDelivery
from structures.models import EveStructure
from structures.reported import absorb_reported_structure

from .test_universe import AMAMAKE, UniverseFixture

URL = "/api/universe/structures"
# Who holds which intel feature here: "member" is a Strategic FC and
# "sibling_member" a scout. Everyone else is a plain pilot.
GRANTS = {("member", "fleets.manage_any"), ("sibling_member", "intel.tasks")}
HIDDEN_FIELDS = {
    "is_target": False,
    "target_note": "",
    "targeted_by": None,
    "targeted_at": None,
    "condition": "",
    "condition_by": None,
    "condition_at": None,
}


def _granted(user, feature):
    if feature == "structures.view":
        return True
    return (user.username, feature) in GRANTS


class StructureHitlistTests(UniverseFixture):
    def setUp(self):
        super().setUp()
        # Each module imports the check under its own name.
        for module in (
            "intel.services.tasks",
            "universe.router",
            "universe.endpoints.put_structure_condition",
            "universe.endpoints.put_structure_target",
        ):
            patcher = patch(f"{module}.can_use_feature", _granted)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.fc = self.pilots["member"]
        self.scout = self.pilots["sibling_member"]
        self.pilot = self.pilots["sibling_steward"]
        self.target = self.structures["alliance"]

    def mark(self, user, structure=None, is_target=True, note="Kill it"):
        structure = structure or self.target
        return self.send(
            user,
            "put",
            f"{URL}/{structure.id}/target",
            {"is_target": is_target, "note": note},
        )

    def observe(self, user, condition, structure=None, task_id=None):
        structure = structure or self.target
        return self.send(
            user,
            "put",
            f"{URL}/{structure.id}/condition",
            {"condition": condition, "task_id": task_id},
        )

    def read(self, user, structure=None):
        structure = structure or self.target
        return self.get(user, f"{URL}/{structure.id}").json()

    def assertUntouched(self, structure):
        structure.refresh_from_db()
        self.assertFalse(structure.is_target)
        self.assertEqual(structure.target_note, "")
        self.assertEqual(structure.condition, "")

    def test_fc_marks_and_unmarks(self):
        response = self.mark(self.fc)
        self.assertEqual(response.status_code, 200)
        row = response.json()
        self.target.refresh_from_db()
        self.assertEqual(self.target.targeted_by, self.fc)
        self.assertTrue(row["is_target"])
        self.assertEqual(row["target_note"], "Kill it")
        self.assertIsNotNone(row["targeted_by"])
        self.assertIsNotNone(row["targeted_at"])

        row = self.mark(self.fc, is_target=False, note="Ignored").json()
        self.assertFalse(row["is_target"])
        self.assertEqual(row["target_note"], "")
        self.assertIsNone(row["targeted_by"])
        self.assertIsNone(row["targeted_at"])

    def test_target_note_is_limited(self):
        self.assertEqual(self.mark(self.fc, note="x" * 201).status_code, 422)
        self.assertUntouched(self.target)

    def test_only_managers_mark_targets(self):
        for user in (self.scout, self.pilot):
            self.assertEqual(self.mark(user).status_code, 403)
        self.assertUntouched(self.target)

    def test_scout_records_a_condition_and_state_is_unchanged(self):
        state = self.target.state
        row = self.observe(self.scout, "low_power").json()
        self.target.refresh_from_db()
        self.assertEqual(self.target.condition_by, self.scout)
        self.assertEqual(row["condition"], "low_power")
        self.assertIsNotNone(row["condition_by"])
        self.assertIsNotNone(row["condition_at"])
        self.assertEqual(row["state"], state)
        self.target.refresh_from_db()
        self.assertEqual(self.target.state, state)

        row = self.observe(self.scout, "").json()
        self.assertEqual(row["condition"], "")
        self.assertIsNone(row["condition_by"])
        self.assertIsNone(row["condition_at"])

    def test_plain_pilot_cannot_record_a_condition(self):
        response = self.observe(self.pilot, "abandoned")
        self.assertEqual(response.status_code, 403)
        self.assertUntouched(self.target)

    def test_unknown_condition_is_refused(self):
        self.assertEqual(self.observe(self.scout, "on_fire").status_code, 422)

    def test_hidden_structure_answers_like_a_missing_one(self):
        # The private structure is hidden from the scout. The FC here is a
        # plain corp member, so it is hidden from them too.
        hidden = self.structures["private"]
        missing = EveStructure(id=987654)
        for structure in (hidden, missing):
            for response in (
                self.mark(self.fc, structure=structure),
                self.observe(self.scout, "abandoned", structure=structure),
            ):
                self.assertEqual(response.status_code, 404)
                self.assertEqual(
                    response.json()["detail"], "Structure not found"
                )
        self.assertUntouched(hidden)

    def test_only_intel_pilots_read_the_fields(self):
        self.mark(self.fc)
        self.observe(self.scout, "reinforced")
        for user in (self.fc, self.scout):
            row = self.read(user)
            self.assertTrue(row["is_target"])
            self.assertEqual(row["condition"], "reinforced")

        row = self.read(self.pilot)
        self.assertEqual(
            {key: row[key] for key in HIDDEN_FIELDS}, HIDDEN_FIELDS
        )
        listed = self.get(self.pilot, URL).json()["structures"]
        for row in listed:
            self.assertEqual(
                {key: row[key] for key in HIDDEN_FIELDS}, HIDDEN_FIELDS
            )

    def test_condition_is_delivered_to_the_taken_task(self):
        task = IntelTask.objects.create(
            kind=IntelTask.Kind.CHECK_STRUCTURE,
            solar_system_id=AMAMAKE,
            system_name="Amamake",
            structure=self.target,
            batch="batch",
            status=IntelTask.Status.TAKEN,
            taken_by=self.scout,
            taken_at=timezone.now(),
            expires_at=timezone.now() + timedelta(days=1),
        )
        response = self.observe(self.scout, "abandoned", task_id=task.id)
        self.assertEqual(response.status_code, 200)
        delivery = task.deliveries.get()
        self.assertEqual(delivery.kind, IntelTaskDelivery.Kind.STRUCTURE)
        self.assertEqual(delivery.structure_id, self.target.id)
        self.target.refresh_from_db()
        self.assertEqual(self.target.condition_by, self.scout)

    def test_esi_sync_moves_intel_tasks_to_the_esi_row(self):
        self.observe(self.scout, "low_power", structure=self.reported)
        task = IntelTask.objects.create(
            kind=IntelTask.Kind.CHECK_STRUCTURE,
            solar_system_id=self.reported.system_id,
            system_name=self.reported.system_name,
            structure=self.reported,
            expires_at=timezone.now() + timedelta(days=1),
        )
        delivery = IntelTaskDelivery.objects.create(
            task=task,
            kind=IntelTaskDelivery.Kind.STRUCTURE,
            structure=self.reported,
        )
        esi = EveStructure.objects.create(
            id=2000,
            system_id=self.reported.system_id,
            system_name=self.reported.system_name,
            type_id=self.reported.type_id,
            type_name=self.reported.type_name,
            name="TU-O0T - Cerulean Cave",
            corporation=self.corp,
        )
        self.assertEqual(absorb_reported_structure(esi), 1)
        task.refresh_from_db()
        delivery.refresh_from_db()
        self.assertEqual(task.structure_id, esi.pk)
        self.assertEqual(delivery.structure_id, esi.pk)

    def test_esi_sync_keeps_what_was_said_about_a_reported_row(self):
        self.mark(self.fc, structure=self.reported)
        self.observe(self.scout, "low_power", structure=self.reported)
        esi = EveStructure.objects.create(
            id=2000,
            system_id=self.reported.system_id,
            system_name=self.reported.system_name,
            type_id=self.reported.type_id,
            type_name=self.reported.type_name,
            name="TU-O0T - Cerulean Cave",
            corporation=self.corp,
        )
        self.assertEqual(absorb_reported_structure(esi), 1)
        esi.refresh_from_db()
        self.assertTrue(esi.is_target)
        self.assertEqual(esi.target_note, "Kill it")
        self.assertEqual(esi.targeted_by, self.fc)
        self.assertEqual(esi.condition, "low_power")
        self.assertEqual(esi.condition_by, self.scout)

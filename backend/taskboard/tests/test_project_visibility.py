"""A project leader reads the tasks they could open themselves, and may only
hand the lead to someone they could give a task to."""

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from groups.helpers.feature_access import clear_feature_cache
from taskboard.models import Project, ProjectStage, Task, TeamKind
from taskboard.queries import project_detail, visible_projects
from taskboard.tests.test_tasks import make_pilot


class ProjectVisibilityTestCase(TestCase):
    def setUp(self):
        super().setUp()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.client = Client()
        self.root = User.objects.create_superuser("root", "r@x", "pw")
        alliance = EveAlliance.objects.create(
            alliance_id=99011978, name="Minmatar Fleet Alliance"
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=98726134, name="Rattini Tribe", alliance=alliance
        )
        self.leader = make_pilot("Leader", 9400, 98726134)
        self.corporation.directors.add(
            EveCharacter.objects.get(character_id=9400)
        )
        self.stranger = make_pilot("Stranger", 9401)

    def _project(self):
        project = Project.objects.create(
            name="Shared push", lead=self.root, created_by=self.root
        )
        stage = ProjectStage.objects.create(project=project, name="Tasks")
        return project, stage

    def test_a_leader_sees_only_the_tasks_they_could_open(self):
        project, stage = self._project()
        theirs = Task.objects.create(
            title="Mine",
            kind=Task.KIND_ASSIGNED,
            project=project,
            stage=stage,
            user=self.leader,
            created_by=self.root,
            opened_at=timezone.now(),
            last_activity_at=timezone.now(),
        )
        other = Task.objects.create(
            title="Someone else's",
            kind=Task.KIND_ASSIGNED,
            project=project,
            stage=stage,
            user=self.stranger,
            created_by=self.root,
            opened_at=timezone.now(),
            last_activity_at=timezone.now(),
        )
        detail = project_detail(self.leader, project)
        ids = {
            t["id"]
            for stage_row in detail["stages"]
            for t in stage_row["tasks"]
        }
        self.assertIn(theirs.pk, ids)
        self.assertNotIn(other.pk, ids)
        lead_view = project_detail(self.root, project)
        all_ids = {
            t["id"]
            for stage_row in lead_view["stages"]
            for t in stage_row["tasks"]
        }
        self.assertEqual(all_ids, {theirs.pk, other.pk})

    def test_a_leader_lists_only_their_own_projects(self):
        project, _ = self._project()
        mine = Project.objects.create(
            name="Started here", lead=self.leader, created_by=self.leader
        )
        ids = set(visible_projects(self.leader).values_list("pk", flat=True))
        self.assertEqual(ids, {mine.pk})
        self.assertIn(
            project.pk,
            set(visible_projects(self.root).values_list("pk", flat=True)),
        )

    def test_a_leader_lists_projects_holding_their_teams_tasks(self):
        project, stage = self._project()
        other, other_stage = self._project()
        Task.objects.create(
            title="For the corporation's directors",
            kind=Task.KIND_ASSIGNED,
            project=project,
            stage=stage,
            team_kind=TeamKind.CORPORATION,
            team_id=self.corporation.corporation_id,
            team_role="leaders",
            created_by=self.root,
            opened_at=timezone.now(),
            last_activity_at=timezone.now(),
        )
        Task.objects.create(
            title="For another corporation",
            kind=Task.KIND_ASSIGNED,
            project=other,
            stage=other_stage,
            team_kind=TeamKind.CORPORATION,
            team_id=12345,
            team_role="leaders",
            created_by=self.root,
            opened_at=timezone.now(),
            last_activity_at=timezone.now(),
        )
        ids = set(visible_projects(self.leader).values_list("pk", flat=True))
        self.assertEqual(ids, {project.pk})
        self.assertNotIn(
            project.pk,
            set(visible_projects(self.stranger).values_list("pk", flat=True)),
        )

    def test_a_leader_cannot_hand_the_lead_to_anyone(self):
        response = self.client.post(
            "/api/tasks/projects",
            data={"name": "Mine now", "lead_id": self.stranger.pk},
            content_type="application/json",
            **auth_headers(self.leader),
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Project.objects.filter(name="Mine now").exists())

    def test_a_leader_may_lead_their_own_project(self):
        response = self.client.post(
            "/api/tasks/projects",
            data={"name": "Mine", "lead_id": self.leader.pk},
            content_type="application/json",
            **auth_headers(self.leader),
        )
        self.assertEqual(response.status_code, 201, response.content)


class TemplateListTestCase(TestCase):
    def test_templates_are_for_leaders(self):
        pilot = make_pilot("Plain", 9410)
        response = Client().get("/api/tasks/templates", **auth_headers(pilot))
        self.assertEqual(response.status_code, 403)
        root = User.objects.create_superuser("root2", "r@x", "pw")
        clear_feature_cache()
        response = Client().get("/api/tasks/templates", **auth_headers(root))
        self.assertEqual(response.status_code, 200)

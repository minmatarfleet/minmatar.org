"""The tools whose changes a person approves on the site (#3850, step 6):
who decides, that they read all of it, and that it is done as them."""

from agent_access.tests.test_change_tools import ChangeCase
from app.testing import auth_headers
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from learning.models import Certificate, MentorClass, UserCertificateAward
from manage_hub.models import AssistantRequest
from surveys.models import SurveyCampaign
from taskboard.models import Task
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)


class WaitingCase(ChangeCase):
    def setUp(self):
        super().setUp()
        SyncCommand().handle()
        clear_feature_cache()

    def filed(self, tool, **args) -> AssistantRequest:
        preview = self.preview(tool, **args)
        data, result = self.result(tool, **args, **self.confirmed(preview))
        self.assertFalse(result["isError"], result)
        self.assertFalse(data["saved"])
        return AssistantRequest.objects.get(pk=data["request"])

    def page(self, request, user):
        return self.client.get(
            f"/api/manage/requests/{request.pk}", **auth_headers(user)
        )

    def approve(self, request, user):
        [row] = self.page(request, user).json()["changes"]
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"/api/manage/requests/{request.pk}/approve",
                {"changes": [{"id": row["id"], "now": row["now"]}]},
                content_type="application/json",
                **auth_headers(user),
            )


class GiveTaskWaitsTest(WaitingCase):
    def test_the_pilot_approves_their_own_task_for_someone(self):
        self.corporation(98000001, ceo=self.pilot)
        recruit = self.member("recruit")
        self.main_in(recruit, 9300, 98000001)
        details = "Bring all ten of them. " * 30
        request = self.filed(
            "give_task",
            action="give",
            to="pilot 9300",
            title="Move the Rifters",
            details=details,
        )
        self.assertFalse(Task.objects.filter(user=recruit).exists())
        self.assertEqual(self.page(request, self.superuser()).status_code, 404)
        [row] = self.page(request, self.pilot).json()["changes"]
        self.assertIn(details.strip(), row["new"])
        self.assertEqual(self.approve(request, self.pilot).status_code, 200)
        task = Task.objects.get(user=recruit)
        self.assertEqual(task.created_by, self.pilot)


class ChangeClassWaitsTest(WaitingCase):
    def setUp(self):
        super().setUp()
        group = TribeGroup.objects.filter(code="pulse.thinkspeak").first()
        if group is None:
            group = TribeGroup.objects.create(
                tribe=Tribe.objects.create(name="Pulse", slug="pulse"),
                name="Thinkspeak",
                code="pulse.thinkspeak",
            )
        self.chief = self.member("chief")
        TribeGroupChief.objects.create(
            tribe_group=group, user=self.chief, region="US"
        )
        for user in (self.pilot, self.chief):
            TribeGroupMembership.objects.create(
                tribe_group=group,
                user=user,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        SyncCommand().handle()
        clear_feature_cache()

    def test_a_thinkspeak_chief_approves_a_class(self):
        outline = "How to hold a point.\n" * 40
        request = self.filed(
            "change_class",
            action="create",
            title="Tackle for beginners",
            summary="Hold them down",
            outline=outline,
        )
        self.assertFalse(MentorClass.objects.exists())
        [row] = self.page(request, self.chief).json()["changes"]
        self.assertIn(outline.strip(), row["new"])
        # Holding the feature isn't deciding.
        refused = self.client.post(
            f"/api/manage/requests/{request.pk}/approve",
            {"changes": [{"id": row["id"], "now": row["now"]}]},
            content_type="application/json",
            **auth_headers(self.pilot),
        )
        self.assertIn(refused.status_code, (403, 404))
        self.assertFalse(MentorClass.objects.exists())
        self.assertEqual(self.approve(request, self.chief).status_code, 200)
        made = MentorClass.objects.get()
        self.assertEqual(
            (made.author, made.status),
            (self.chief, MentorClass.STATUS_DRAFT),
        )

    def test_a_name_that_fits_someone_else_since_is_refused(self):
        Certificate.objects.create(slug="basics", title="Tackle basics")
        stu = self.member("stu")
        self.main_in(stu, 9400, 98000009)
        args = {
            "action": "give",
            "certificate": "Tackle",
            "pilot": "Pilot 9400",
            "note": "Taught it for a year",
        }
        preview = self.preview("change_certificate_award", **args)
        request = self.filed("change_certificate_award", **args)
        Certificate.objects.create(slug="tackle", title="Tackle")
        self.refused(
            "one clear target",
            "change_certificate_award",
            **args,
            **self.confirmed(preview),
        )
        [row] = self.page(request, self.chief).json()["changes"]
        self.assertFalse(row["exists"])
        self.assertEqual(self.approve(request, self.chief).status_code, 409)
        self.assertFalse(UserCertificateAward.objects.exists())


class SurveyWaitsTest(WaitingCase):
    def test_a_superuser_approves_a_survey(self):
        self.pilot.is_superuser = True
        self.pilot.save()
        request = self.filed(
            "change_survey", action="start", year=2027, quarter=2
        )
        self.assertFalse(SurveyCampaign.objects.filter(year=2027).exists())
        self.assertEqual(
            self.page(request, self.member("other")).status_code, 404
        )
        self.assertEqual(self.approve(request, self.pilot).status_code, 200)
        self.assertTrue(SurveyCampaign.objects.filter(year=2027).exists())

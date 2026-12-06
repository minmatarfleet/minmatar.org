"""The results report counts responses one way and orders rating options as
the survey asks them (#3409)."""

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from app.testing import make_token
from surveys.constants import STATUS_CLOSED, STATUS_OPEN
from surveys.helpers.aggregation import compute_aggregates
from surveys.models import SurveyAnswer, SurveyCampaign, SurveyResponse

BASE = "/api/surveys"


class ReportCountTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.manager = User.objects.create(username="exec", is_superuser=True)
        self.auth = {
            "HTTP_AUTHORIZATION": f"Bearer {make_token(self.manager)}"
        }
        self.campaign = SurveyCampaign.objects.create(
            year=2027,
            quarter=1,
            definition_key="community",
            title="2027 Q1",
            status=STATUS_OPEN,
            opens_at=timezone.now(),
        )

    def _respond(self, name, satisfaction=4):
        resp = SurveyResponse.objects.create(
            campaign=self.campaign, user=User.objects.create(username=name)
        )
        SurveyAnswer.objects.create(
            response=resp,
            question_key="core.satisfaction",
            numeric_value=satisfaction,
        )
        return resp

    def _close(self):
        self.campaign.status = STATUS_CLOSED
        self.campaign.save()

    def _report(self):
        r = self.client.get(f"{BASE}/{self.campaign.pk}/report", **self.auth)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    @staticmethod
    def _question(body, key):
        return next(
            q
            for s in body["sections"]
            for q in s["questions"]
            if q["key"] == key
        )

    def test_question_n_never_exceeds_the_response_count(self):
        """A stale snapshot kept answers of responses that are gone."""
        responses = [self._respond(f"p{i}") for i in range(4)]
        compute_aggregates(self.campaign)
        responses[0].delete()
        responses[1].delete()
        self._close()

        body = self._report()

        self.assertEqual(body["response_count"], 2)
        self.assertEqual(self._question(body, "core.satisfaction")["n"], 2)

    def test_open_survey_counts_responses_since_the_last_snapshot(self):
        self._respond("a")
        compute_aggregates(self.campaign)
        self._respond("b")

        body = self._report()

        self.assertEqual(body["response_count"], 2)
        self.assertEqual(self._question(body, "core.satisfaction")["n"], 2)

    def test_matrix_options_come_in_survey_order(self):
        """The tribes chart ordered columns by first vote: 4, 5, N/A, 3, 2."""
        resp = SurveyResponse.objects.create(
            campaign=self.campaign, user=User.objects.create(username="t")
        )
        SurveyAnswer.objects.create(
            response=resp, question_key="ops.teams", json_value={"x": "4"}
        )

        teams = self._question(self._report(), "ops.teams")

        self.assertEqual(teams["options"], ["1", "2", "3", "4", "5", "N/A"])
        self.assertEqual(teams["scale_kind"], "rating")

    def test_closed_survey_without_a_snapshot_is_computed(self):
        self._respond("a")
        self._close()

        body = self._report()

        self.assertEqual(self._question(body, "core.satisfaction")["n"], 1)

    def test_closed_survey_with_a_matching_snapshot_is_left_alone(self):
        self._respond("a")
        self._close()
        compute_aggregates(self.campaign)
        before = set(self.campaign.aggregates.values_list("pk", flat=True))

        self._report()

        after = set(self.campaign.aggregates.values_list("pk", flat=True))
        self.assertEqual(before, after)

    def test_results_and_corp_report_refresh_stale_aggregates_too(self):
        responses = [self._respond(f"p{i}") for i in range(3)]
        compute_aggregates(self.campaign)
        responses[0].delete()
        self._close()

        r = self.client.get(f"{BASE}/{self.campaign.pk}/results", **self.auth)
        self.assertEqual(r.status_code, 200, r.content)
        n = next(
            a["n"]
            for a in r.json()["aggregates"]
            if a["question_key"] == "core.satisfaction"
        )
        self.assertEqual(n, 2)

        responses[1].delete()
        r = self.client.get(
            f"{BASE}/{self.campaign.pk}/corp-report", **self.auth
        )
        self.assertEqual(r.status_code, 200, r.content)
        agg = self.campaign.aggregates.get(
            question_key="core.satisfaction", segment_key="all"
        )
        self.assertEqual(agg.n, 1)

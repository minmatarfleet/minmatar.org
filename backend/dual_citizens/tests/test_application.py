"""Saying yes, or no, on an application."""

from django.db.models import signals

from applications.models import EveCorporationApplication
from dual_citizens.helpers import active_flag
from dual_citizens.models import DualCitizenFlag
from dual_citizens.notices import notify_ceo
from dual_citizens.tests.helpers import (
    OTHER_CORP,
    OUR_CORP,
    DualCitizenTestCase,
)
from notifications.models import NotificationDelivery
from notifications.types.dual_citizens import NOT_ONE_KEY


class DualCitizenApplicationTestCase(DualCitizenTestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        self.corporation.recruitment_active = True
        self.corporation.save()
        self.main.corporation_id = OTHER_CORP
        self.main.save()

    def apply(self, **extra):
        return self.client.post(
            f"/api/applications/corporations/{OUR_CORP}/applications",
            {"description": "I like your fleets.", **extra},
            content_type="application/json",
            **self.headers,
        )

    def test_yes_flags_the_applicant(self):
        response = self.apply(dual_citizen=True)
        self.assertEqual(200, response.status_code, response.content)
        flag = active_flag(self.user)
        self.assertEqual(DualCitizenFlag.Source.APPLICATION, flag.source)

    def test_no_or_an_older_page_flags_nobody(self):
        self.assertEqual(200, self.apply(dual_citizen=False).status_code)
        EveCorporationApplication.objects.all().delete()
        self.assertEqual(200, self.apply().status_code)
        self.assertIsNone(active_flag(self.user))

    def test_a_refused_application_flags_nobody(self):
        self.assertEqual(200, self.apply().status_code)
        self.assertEqual(400, self.apply(dual_citizen=True).status_code)
        self.assertIsNone(active_flag(self.user))

    def test_an_applicants_answer_goes_to_the_ceo_they_apply_to(self):
        ceo = self.make_user("ceo", 1003)
        self.corporation.ceo = self.make_pilot(ceo, 9, "Edda", OUR_CORP)
        self.corporation.save()
        self.apply(dual_citizen=True)
        flag = active_flag(self.user)
        flag.answer = "Ticked the wrong box"
        notify_ceo(flag)
        sent = NotificationDelivery.objects.get(notification_type=NOT_ONE_KEY)
        self.assertEqual(ceo, sent.user)
        self.assertIn(f"/application/{OUR_CORP}/", sent.payload["url"])

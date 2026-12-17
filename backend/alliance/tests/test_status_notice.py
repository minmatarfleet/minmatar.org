"""Pilots hear when an officer promotes them off trial, puts them on leave,
or takes them off leave: one Discord embed each, sent once per change.
Automatic changes and the admin CSV upload stay silent."""

from django.contrib.auth.models import User

from alliance.helpers.status_notice import notice_kind, notify_status_change
from alliance.tasks import apply_status_change
from alliance.tests.test_bulk_status import (
    CORP_ID,
    OTHER_CORP_ID,
    MembersTabTestCase,
    _discord_signals,
)
from app.testing import make_token
from eveonline.models import EveCorporation
from groups.helpers import (
    process_bulk_community_status_row,
    reconcile_community_status_for_affiliation,
)
from groups.models import UserCommunityStatus
from notifications.models import NotificationDelivery
from notifications.registry import get_type
from notifications.service import _render_payload
from notifications.types.community import STATUS_CHANGED_KEY


def setUpModule():
    for signal, receiver, sender, uid in _discord_signals():
        signal.disconnect(receiver, sender=sender, dispatch_uid=uid)


def tearDownModule():
    for signal, receiver, sender, uid in _discord_signals():
        signal.connect(receiver, sender=sender, dispatch_uid=uid)


MEMBER_URL = f"/api/eveonline/corporations/corporations/{CORP_ID}/members"


class StatusNoticeTestCase(MembersTabTestCase):
    def _single(self, user, action, character_id):
        path = "promote" if action == "promote" else "status"
        data = {} if action == "promote" else {"action": action}
        response = self.client.post(
            f"{MEMBER_URL}/{character_id}/{path}",
            data=data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )
        self.assertEqual(response.status_code, 200, response.content)

    def _notices(self, user):
        return list(
            NotificationDelivery.objects.filter(
                user=user, notification_type=STATUS_CHANGED_KEY
            ).order_by("pk")
        )

    def _notice(self, user):
        notices = self._notices(user)
        self.assertEqual(len(notices), 1, notices)
        self.assertEqual(notices[0].channel, "discord")
        return notices[0].payload

    def test_promoted_off_trial_single_and_bulk(self):
        single = self._trial("single", 4001, "Single Pilot")
        bulk = self._trial("bulk", 4002, "Bulk Pilot")
        self._single(self.director, "promote", 4001)
        self.assertEqual(
            self._outcomes(self._post(self.director, "promote", 4002)),
            ["queued"],
        )
        for pilot in (single, bulk):
            payload = self._notice(pilot)
            self.assertEqual(payload["title"], "You're a full member")
            self.assertIn("Your FOSFO trial is over", payload["body"])
            self.assertEqual(payload["feature_label"], "Community")

    def test_leave_names_the_ceo(self):
        pilot = self._pilot("own", 4001, "Own Pilot", status="active")
        self._single(self.ceo, "leave", 4001)
        payload = self._notice(pilot)
        self.assertEqual(payload["title"], "You're on leave")
        self.assertIn("message Boss", payload["body"])
        self.assertNotIn("trial", payload["body"])
        self.assertIn("/alliance/corporations/", payload["url"])

    def test_leave_from_another_corps_tab_names_the_pilots_own_ceo(self):
        other_ceo = self._pilot("otherceo", 3003, "Other Boss", OTHER_CORP_ID)
        self.other.ceo = other_ceo.eveplayer.primary_character
        self.other.save()
        pilot = self._pilot(
            "otherpilot", 4003, "Other Pilot", OTHER_CORP_ID, status="active"
        )
        # A superuser acting from FOSFO's Members tab.
        apply_status_change(self.admin.pk, pilot.pk, "leave", CORP_ID)
        payload = self._notice(pilot)
        self.assertIn("You're on leave in OTHR", payload["body"])
        self.assertIn("message Other Boss", payload["body"])
        self.assertNotIn("FOSFO", payload["body"])

    def test_promote_from_another_corps_tab_names_the_pilots_own_corp(self):
        pilot = self._trial("othertrial", 4004, "Other Trial", OTHER_CORP_ID)
        apply_status_change(self.admin.pk, pilot.pk, "promote", CORP_ID)
        payload = self._notice(pilot)
        self.assertIn("Your OTHR trial is over", payload["body"])

    def test_main_outside_the_alliance_falls_back_to_the_tabs_corp(self):
        # The main sits in a corp the site tracks but that isn't in the
        # alliance; the notice names the corp whose tab made the change.
        EveCorporation.objects.create(
            corporation_id=98000099, name="Outside Corp", ticker="OUTS"
        )
        pilot = self._pilot(
            "outsider", 4005, "Outside Main", 98000099, status="active"
        )
        apply_status_change(self.admin.pk, pilot.pk, "leave", CORP_ID)
        payload = self._notice(pilot)
        self.assertIn("You're on leave in FOSFO", payload["body"])
        self.assertIn("message Boss", payload["body"])
        self.assertNotIn("OUTS", payload["body"])

    def test_leave_from_trial_says_the_trial_is_paused(self):
        pilot = self._trial("trial", 4001, "Trial Pilot")
        self.assertEqual(
            self._outcomes(self._post(self.ceo, "leave", 4001)), ["queued"]
        )
        self.assertIn("Your trial is paused", self._notice(pilot)["body"])

    def test_back_from_leave_active_and_on_trial(self):
        active = self._pilot("own", 4001, "Own Pilot", status="active")
        trial = self._trial("trial", 4002, "Trial Pilot")
        for character_id in (4001, 4002):
            self._single(self.ceo, "leave", character_id)
            self._single(self.director, "restore", character_id)
        back_active = self._notices(active)[-1].payload
        back_trial = self._notices(trial)[-1].payload
        self.assertEqual(back_active["title"], "Welcome back")
        self.assertIn("pings are back on", back_active["body"])
        self.assertIn(
            "Your trial picks up where it left off", back_trial["body"]
        )
        self.assertEqual(len(self._notices(active)), 2)

    def test_a_second_run_sends_nothing_new(self):
        trial = self._trial("trial", 4001, "Trial Pilot")
        apply_status_change(self.director.pk, trial.pk, "promote", CORP_ID)
        apply_status_change(self.director.pk, trial.pk, "promote", CORP_ID)
        own = self._pilot("own", 4002, "Own Pilot", status="active")
        apply_status_change(self.ceo.pk, own.pk, "leave", CORP_ID)
        apply_status_change(self.ceo.pk, own.pk, "leave", CORP_ID)
        self.assertEqual(len(self._notices(trial)), 1)
        self.assertEqual(len(self._notices(own)), 1)
        # Calling the helper again for the same change is deduped too.
        notify_status_change(own, "active", "on_leave", self.corporation)
        self.assertEqual(len(self._notices(own)), 1)

    def test_no_discord_no_notice_and_the_change_stands(self):
        pilot = self._pilot(
            "nodiscord", 4001, "Quiet Pilot", status="trial", discord=False
        )
        self._single(self.director, "promote", 4001)
        self.assertEqual(self._status(pilot), "active")
        self.assertEqual(self._notices(pilot), [])

    def test_csv_upload_and_affiliation_cleanup_stay_silent(self):
        pilot = self._pilot("own", 4001, "Own Pilot", status="active")
        process_bulk_community_status_row(
            {"username": "own", "community_status": "on_leave"},
            1,
            "bulk upload",
            changed_by_user_id=self.admin.pk,
        )
        self.assertEqual(self._status(pilot), "on_leave")
        # No affiliation: leave ends automatically.
        reconcile_community_status_for_affiliation(pilot)
        self.assertEqual(self._status(pilot), "active")
        self.assertEqual(self._notices(pilot), [])

    def test_a_refused_change_sends_nothing(self):
        outsider = User.objects.create(username="outsider")
        pilot = self._pilot("own", 4001, "Own Pilot", status="active")
        response = self.client.post(
            f"{MEMBER_URL}/4001/status",
            data={"action": "leave"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(outsider)}",
        )
        self.assertEqual(response.status_code, 403)
        # Promote only starts from trial.
        apply_status_change(self.director.pk, pilot.pk, "promote", CORP_ID)
        self.assertEqual(self._status(pilot), "active")
        self.assertEqual(self._notices(pilot), [])

    def test_alumni_keeps_its_own_message(self):
        self.assertIsNone(
            notice_kind("active", UserCommunityStatus.STATUS_ALUMNI)
        )

    def test_renders_without_a_corporation(self):
        payload = _render_payload(
            get_type(STATUS_CHANGED_KEY), {"kind": "on_leave"}
        )
        self.assertIn("your corporation", payload["body"])
        self.assertIn("message your CEO", payload["body"])

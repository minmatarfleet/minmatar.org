"""Taking someone off leave puts them back where they were (#3512): a pilot
paused on trial comes back on trial, not promoted. The single button and the
bulk action behave the same."""

from alliance.helpers import health_snapshot_patch
from alliance.helpers.health_hygiene import trial_starts_from_history
from alliance.models import AllianceHealthSnapshot
from alliance.tests.test_bulk_status import (
    CORP_ID,
    MembersTabTestCase,
    _discord_signals,
)
from app.testing import make_token
from groups.models import UserCommunityStatusHistory


def setUpModule():
    for signal, receiver, sender, uid in _discord_signals():
        signal.disconnect(receiver, sender=sender, dispatch_uid=uid)


def tearDownModule():
    for signal, receiver, sender, uid in _discord_signals():
        signal.connect(receiver, sender=sender, dispatch_uid=uid)


MEMBER_URL = f"/api/eveonline/corporations/corporations/{CORP_ID}/members"


class RestoreFromLeaveTestCase(MembersTabTestCase):
    def _single(self, user, action, character_id):
        return self.client.post(
            f"{MEMBER_URL}/{character_id}/status",
            data={"action": action},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def _insights(self, user, character_id):
        response = self.client.get(
            f"{MEMBER_URL}/{character_id}/insights",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def _leave(self, character_id):
        response = self._single(self.ceo, "leave", character_id)
        self.assertEqual(response.status_code, 200, response.content)

    def _restore(self, how, character_id):
        """Take the pilot off leave as the director, with the single button
        or the bulk action."""
        if how == "single":
            response = self._single(self.director, "restore", character_id)
            self.assertEqual(response.status_code, 200, response.content)
            return
        self.assertEqual(
            self._outcomes(self._post(self.director, "restore", character_id)),
            ["queued"],
        )

    def _offered(self, character_id):
        return self._insights(self.director, character_id)["restore_status"]

    def test_trial_on_leave_comes_back_on_trial(self):
        for how, character_id in (("single", 4001), ("bulk", 4002)):
            pilot = self._trial(how, character_id, f"Trial {how}")
            self._leave(character_id)
            self.assertEqual(self._status(pilot), "on_leave")
            self.assertEqual(self._offered(character_id), "trial")

            self._restore(how, character_id)
            self.assertEqual(self._status(pilot), "trial", how)
            latest = self._latest(pilot)
            self.assertEqual(
                (latest.from_status, latest.to_status), ("on_leave", "trial")
            )
            self.assertEqual(latest.changed_by, self.director)
            # Promoting is still its own step.
            self.assertTrue(
                self._insights(self.director, character_id)["can_promote"]
            )

    def test_single_restore_answers_with_trial(self):
        self._trial("pilot", 4001, "Vosk Arran")
        self._leave(4001)
        response = self._single(self.director, "restore", 4001)
        self.assertEqual(response.json(), {"community_status": "trial"})

    def test_active_on_leave_comes_back_active(self):
        for how, character_id in (("single", 4001), ("bulk", 4002)):
            pilot = self._pilot(
                how, character_id, f"Member {how}", status="active"
            )
            self._leave(character_id)
            self.assertEqual(self._offered(character_id), "active")
            self._restore(how, character_id)
            self.assertEqual(self._status(pilot), "active", how)

    def test_no_history_comes_back_active(self):
        for how, character_id in (("single", 4001), ("bulk", 4002)):
            pilot = self._pilot(
                how, character_id, f"Away {how}", status="on_leave"
            )
            UserCommunityStatusHistory.objects.filter(user=pilot).delete()
            self.assertEqual(self._offered(character_id), "active")
            self._restore(how, character_id)
            self.assertEqual(self._status(pilot), "active", how)

    def test_the_latest_leave_decides(self):
        """On trial, on leave, back on trial, promoted, on leave again: back
        as active."""
        pilot = self._trial("pilot", 4001, "Vosk Arran")
        self._leave(4001)
        self._restore("single", 4001)
        self.assertEqual(self._status(pilot), "trial")
        self.assertEqual(
            self._outcomes(self._post(self.director, "promote", 4001)),
            ["queued"],
        )
        self._leave(4001)
        self.assertEqual(self._offered(4001), "active")
        self._restore("bulk", 4001)
        self.assertEqual(self._status(pilot), "active")

    def test_no_restore_offer_no_restore_status(self):
        self._pilot("member", 4001, "Line Member", status="active")
        data = self._insights(self.director, 4001)
        self.assertNotIn("restore", data["status_actions"])
        self.assertIsNone(data["restore_status"])

    def test_snapshot_counts_follow_the_pilot_back_to_trial(self):
        AllianceHealthSnapshot.objects.create(
            payload={"status": {"trial": 0, "active": 0, "on_leave": 1}}
        )
        health_snapshot_patch.apply_status_change_to_latest_snapshot(
            1, "restore", "on_leave", "trial"
        )
        payload = AllianceHealthSnapshot.objects.get().payload
        self.assertEqual(
            payload["status"], {"trial": 1, "active": 0, "on_leave": 0}
        )

    def test_coming_back_on_trial_keeps_the_trial_start(self):
        pilot = self._trial("pilot", 4001, "Vosk Arran")
        started = trial_starts_from_history({pilot.pk})[pilot.pk]
        self._leave(4001)
        self._restore("single", 4001)
        self.assertEqual(self._status(pilot), "trial")
        self.assertEqual(
            trial_starts_from_history({pilot.pk}), {pilot.pk: started}
        )

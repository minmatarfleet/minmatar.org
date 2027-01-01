"""Leaders and recruiters: what they see of a flag, and turning it on or off."""

from unittest.mock import patch

from django.db import connection
from django.db.models import signals
from django.test.utils import CaptureQueriesContext

from app.testing import auth_headers
from applications.models import EveCorporationApplication
from dual_citizens.helpers import active_flag, answer_not_one, link_character
from dual_citizens.models import DualCitizenFlag
from dual_citizens.tests.helpers import (
    ASSOCIATE_CORP,
    OTHER_CORP,
    OUR_CORP,
    DualCitizenTestCase,
)
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from notifications.models import NotificationDelivery
from notifications.types.dual_citizens import FLAGGED_KEY

REASON = "Told us in voice they also fly elsewhere"


class LeadersTestCase(DualCitizenTestCase):
    """``self.user`` is the pilot; the CEO and a recruiter look at them."""

    def setUp(self):
        super().setUp()
        self.ceo = self.make_user("ceo", 1010)
        chief = self.make_pilot(self.ceo, 10, "Edda Karst", OUR_CORP)
        set_primary_character(self.ceo, chief)
        self.corporation.ceo = chief
        self.recruiter = self.make_user("recruiter", 1011)
        halla = self.make_pilot(self.recruiter, 11, "Halla Brenn", OUR_CORP)
        set_primary_character(self.recruiter, halla)
        self.corporation.save()
        self.corporation.recruiters.add(halla)
        self.stranger = self.make_user("stranger", 1012)
        set_primary_character(
            self.stranger,
            self.make_pilot(self.stranger, 12, "Some Pilot", OUR_CORP),
        )

    def call(self, user, method, path, **body):
        kwargs = {"content_type": "application/json"} if body else {}
        return getattr(self.client, method)(
            f"/api/{path}",
            *([body] if body else []),
            **kwargs,
            **auth_headers(user),
        )

    def member(self, character_id=1):
        return f"dual-citizens/corporations/{OUR_CORP}/members/{character_id}"

    def insights(self, viewer, character_id=1):
        response = self.call(
            viewer,
            "get",
            f"eveonline/corporations/corporations/{OUR_CORP}"
            f"/members/{character_id}/insights",
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()["dual_citizen"]

    def roster(self, viewer):
        response = self.call(
            viewer,
            "get",
            f"eveonline/corporations/corporations/{OUR_CORP}/members",
        )
        return {
            row["character_name"]: row["dual_citizen"]
            for row in response.json()
        }


class MemberFlagTestCase(LeadersTestCase):
    def test_a_ceo_flags_a_member_who_gets_one_dm(self):
        response = self.call(self.ceo, "post", self.member(), reason=REASON)
        self.assertEqual(200, response.status_code, response.content)
        flag = response.json()["flag"]
        self.assertEqual(
            (REASON, "Edda Karst", False, False),
            (
                flag["reason"],
                flag["flagged_by"],
                flag["linked"],
                flag["said_yes"],
            ),
        )
        self.assertEqual(
            1,
            NotificationDelivery.objects.filter(
                notification_type=FLAGGED_KEY
            ).count(),
        )
        self.assertFalse(self.roster(self.ceo)["Member Pilot"]["linked"])
        self.assertIsNone(self.roster(self.ceo)["Edda Karst"])

    def told(self):
        return NotificationDelivery.objects.get(
            notification_type=FLAGGED_KEY
        ).payload

    def test_a_character_in_another_alliance_is_linked_and_they_are_told(self):
        other = self.make_other()
        self.call(self.ceo, "post", self.member(), reason=REASON)
        flag = active_flag(self.user)
        self.assertEqual(other, flag.linked_character)
        self.assertIsNotNone(flag.linked_at)
        told = self.told()
        self.assertIn("Kell Varo", told["title"])
        self.assertIn("change it on your account page", told["body"])
        self.assertTrue(self.roster(self.ceo)["Member Pilot"]["linked"])

    def test_one_without_an_alliance_is_only_asked_about(self):
        """Often a small corporation of their own."""
        self.make_pilot(self.user, 2, "Kell Varo", OTHER_CORP)
        self.call(self.ceo, "post", self.member(), reason=REASON)
        self.assertIsNone(active_flag(self.user).linked_character)
        self.assertIn("Log in with the character", self.told()["body"])

    def test_a_reason_is_required_and_a_second_flag_refused(self):
        for reason in ("  ", "x" * 501):
            response = self.call(
                self.ceo, "post", self.member(), reason=reason
            )
            self.assertIn(response.status_code, (400, 422))
        self.assertIsNone(active_flag(self.user))
        self.flag()
        response = self.call(self.ceo, "post", self.member(), reason=REASON)
        self.assertEqual(400, response.status_code)
        self.assertEqual(1, DualCitizenFlag.objects.count())

    def test_other_members_and_other_corporations_are_refused(self):
        for user in (self.stranger, self.user):
            for method, body in (("post", {"reason": REASON}), ("delete", {})):
                response = self.call(user, method, self.member(), **body)
                self.assertEqual(403, response.status_code)
        outside = self.make_user("outside", 1013)
        self.make_other(outside, 13)
        response = self.call(self.ceo, "post", self.member(13), reason="x")
        self.assertEqual(404, response.status_code)
        self.assertIsNone(active_flag(outside))

    def test_nobody_decides_about_themselves(self):
        response = self.call(self.ceo, "post", self.member(10), reason=REASON)
        self.assertEqual(400, response.status_code)
        self.flag(self.ceo, reason=REASON, by=self.recruiter)
        response = self.call(self.ceo, "delete", self.member(10))
        self.assertEqual(400, response.status_code)
        state = self.insights(self.ceo, 10)
        self.assertFalse(state["can_change"])
        self.assertEqual("", state["flag"]["reason"])
        self.assertIsNone(state["flag"]["flagged_by"])

    def test_removing_ends_the_ask_and_keeps_the_record(self):
        flag = self.flag()
        answer_not_one(self.user, "I left them in November")
        self.assertEqual(
            "I left them in November",
            self.insights(self.recruiter)["flag"]["answer"],
        )
        self.assertTrue(self.roster(self.ceo)["Member Pilot"]["answered"])
        for _ in range(2):
            response = self.call(self.recruiter, "delete", self.member())
            self.assertEqual(200, response.status_code, response.content)
            self.assertIsNone(response.json()["flag"])
        flag.refresh_from_db()
        self.assertEqual(
            ("removed", self.recruiter), (flag.ending, flag.ended_by)
        )
        me = self.call(self.user, "get", "dual-citizens/me").json()
        self.assertFalse(me["flagged"])

    def test_a_removed_pilot_can_be_flagged_again(self):
        self.flag()
        self.call(self.ceo, "delete", self.member())
        response = self.call(self.ceo, "post", self.member(), reason=REASON)
        self.assertEqual(200, response.status_code)

    def test_who_cannot_see_characters_only_sees_that_one_is_linked(self):
        other = self.make_other()
        self.flag(reason=REASON, by=self.ceo)
        link_character(self.user, other)
        self.assertEqual(REASON, self.insights(self.ceo)["flag"]["reason"])
        self.assertEqual(
            "Kell Varo",
            self.insights(self.ceo)["flag"]["character"]["character_name"],
        )
        people = self.make_user("people", 1014)
        with self.in_people_team(people):
            flag = self.insights(people)["flag"]
        self.assertTrue(flag["linked"])
        self.assertIsNone(flag["character"])
        # The reason often names the character.
        self.assertEqual("", flag["reason"])

    def in_people_team(self, user):
        return patch(
            "eveonline.helpers.corporations.permissions.user_in_team",
            side_effect=lambda who, _team: who.pk == user.pk,
        )

    def test_a_member_without_an_account_has_no_flag(self):
        EveCharacter.objects.create(
            character_id=14,
            character_name="Nobody Yet",
            corporation_id=OUR_CORP,
        )
        self.assertEqual(
            {"flag": None, "can_change": False}, self.insights(self.ceo, 14)
        )
        self.assertEqual(
            404,
            self.call(
                self.ceo, "post", self.member(14), reason=REASON
            ).status_code,
        )

    def test_the_roster_reads_flags_in_one_query(self):
        self.flag()
        self.roster(self.ceo)
        one = self.count_roster_queries()
        for number in range(20, 24):
            user = self.make_user(f"more{number}", 1000 + number)
            self.make_pilot(user, number, f"More {number}", OUR_CORP)
            self.flag(user)
        self.assertEqual(one, self.count_roster_queries())

    def count_roster_queries(self):
        with CaptureQueriesContext(connection) as captured:
            self.roster(self.ceo)
        return len(captured)


class ApplicantFlagTestCase(LeadersTestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        self.main.corporation_id = OTHER_CORP
        self.main.save()
        self.application = EveCorporationApplication.objects.create(
            user=self.user, corporation_id=OUR_CORP, description="Hello"
        )
        self.path = f"dual-citizens/applications/{self.application.pk}"

    def test_a_recruiter_flags_and_removes(self):
        state = self.call(self.recruiter, "get", self.path).json()
        self.assertEqual({"flag": None, "can_change": True}, state)
        state = self.call(
            self.recruiter, "post", self.path, reason=REASON
        ).json()
        self.assertEqual("Halla Brenn", state["flag"]["flagged_by"])
        state = self.call(self.recruiter, "delete", self.path).json()
        self.assertIsNone(state["flag"])

    def test_an_applicants_character_isnt_linked_for_them(self):
        """It may be about to move with them."""
        self.make_other()
        response = self.call(self.recruiter, "post", self.path, reason=REASON)
        self.assertEqual(200, response.status_code, response.content)
        self.assertFalse(response.json()["flag"]["linked"])

    def test_the_applicant_and_others_are_refused(self):
        self.flag(reason=REASON, by=self.ceo)
        for user in (self.user, self.stranger):
            for method, body in (
                ("get", {}),
                ("post", {"reason": REASON}),
                ("delete", {}),
            ):
                response = self.call(user, method, self.path, **body)
                self.assertEqual(403, response.status_code)
        self.assertIsNotNone(active_flag(self.user))
        self.assertEqual(
            404,
            self.call(
                self.ceo, "get", "dual-citizens/applications/999"
            ).status_code,
        )

    def test_a_denied_applicant_can_only_be_unflagged(self):
        self.flag()
        self.application.status = "rejected"
        self.application.save()
        self.assertEqual(
            200, self.call(self.recruiter, "delete", self.path).status_code
        )
        response = self.call(self.recruiter, "post", self.path, reason=REASON)
        self.assertEqual(400, response.status_code)

    def test_an_old_application_doesnt_open_another_corporations_pilot(self):
        """They fly with the associates now: their leaders decide."""
        self.flag(reason=REASON, by=self.ceo)
        self.make_pilot(self.user, 31, "Builder Pilot", ASSOCIATE_CORP)
        self.assertEqual(
            200, self.call(self.recruiter, "get", self.path).status_code
        )
        for status in ("accepted", "rejected"):
            self.application.status = status
            self.application.save()
            for method, body in (
                ("get", {}),
                ("post", {"reason": REASON}),
                ("delete", {}),
            ):
                response = self.call(self.recruiter, method, self.path, **body)
                self.assertEqual(403, response.status_code)
        self.assertIsNotNone(active_flag(self.user))

    def test_an_accepted_applicant_who_joined_them_stays_open(self):
        self.flag()
        self.application.status = "accepted"
        self.application.save()
        self.make_pilot(self.user, 31, "Joined Pilot", OUR_CORP)
        self.assertEqual(
            200, self.call(self.recruiter, "get", self.path).status_code
        )

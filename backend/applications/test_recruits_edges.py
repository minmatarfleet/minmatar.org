"""Edge cases of the Recruits tab (#4111), written from the design and
docs/applications/recruits.md rather than from the code."""

from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from esi.models import Token

from alliance.models import AllianceHealthSnapshot
from applications.joined import accept_applications_of_members
from applications.models import EveCorporationApplication
from applications.test_recruits import (
    ASSOCIATE,
    OURS,
    OURS_TOO,
    OUTSIDE,
    URL,
    RecruitsTestCase,
)
from discord.models import DiscordUser
from eveonline.constants import HOLDING_CORPORATION_TICKER
from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from groups.helpers.affiliation_rules import (
    REASON_FIX_TRIAL_COMMAND,
    REASON_NO_LONGER_ALLIANCE,
)
from groups.models import UserCommunityStatusHistory


class EdgeTestCase(RecruitsTestCase):
    def status_change(self, user, before, after, days):
        row = UserCommunityStatusHistory.objects.create(
            user=user, from_status=before, to_status=after
        )
        UserCommunityStatusHistory.objects.filter(pk=row.pk).update(
            changed_at=timezone.now() - timedelta(days=days)
        )

    def make_main(self, user, character):
        EvePlayer.objects.filter(user=user).update(primary_character=character)

    def get_raw(self, value):
        return self.client.get(
            f"{URL}?corporation_id={value}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )


class RecruitsAccessEdgeTest(EdgeTestCase):
    def test_a_director_who_steps_down(self):
        self.lead(self.ours)
        self.recruit()
        self.assertEqual(1, len(self.rows()))
        self.ours.directors.clear()
        self.assertEqual(403, self.get().status_code)
        self.assertEqual(403, self.get(OURS).status_code)

    def test_a_director_who_steps_down_and_still_recruits(self):
        self.lead(self.ours)
        self.manage_applications()
        other, other_main = self.person("other")
        _, mine = self.recruit("mine", by=self.user)
        self.recruit("theirs", by=other)
        self.ours.directors.clear()
        answer = self.answer()
        self.assertEqual("recruiter", answer["view"])
        self.assertEqual(
            [mine.character_name],
            [row["character_name"] for row in answer["recruits"]],
        )
        self.assertNotIn(other_main.character_name, str(answer))

    def test_the_corporation_leaves_the_alliance(self):
        self.lead(self.ours, self.ours_too)
        self.recruit()
        EveCorporation.objects.filter(pk=self.ours.pk).update(alliance=None)
        self.assertEqual(OURS_TOO, self.answer()["corporation_id"])
        self.assertEqual(403, self.get(OURS).status_code)

    def test_a_recruiter_who_leads_a_corporation_outside(self):
        self.lead(self.outside)
        self.manage_applications()
        _, mine = self.recruit("mine", by=self.user)
        self.recruit("into theirs", corporation_id=OUTSIDE)
        answer = self.answer()
        self.assertEqual("recruiter", answer["view"])
        self.assertEqual(
            [mine.character_name],
            [row["character_name"] for row in answer["recruits"]],
        )

    def test_a_leader_whose_main_is_elsewhere(self):
        self.character(self.user, OUTSIDE, main=True)
        alt = self.character(self.user, OURS)
        self.ours.directors.add(alt)
        self.recruit()
        answer = self.answer()
        self.assertEqual(OURS, answer["corporation_id"])
        self.assertEqual(1, len(answer["recruits"]))

    def test_corporation_ids_that_are_not_one_they_lead(self):
        self.lead(self.ours)
        for value in ("abc", "1001.5", "1001,1002", "%00", "NaN"):
            with self.subTest(value=value):
                self.assertEqual(422, self.get_raw(value).status_code)
        for value in ("0", "-1001", str(2**63), str(10**30)):
            with self.subTest(value=value):
                self.assertEqual(403, self.get_raw(value).status_code)

    def assert_list(self, opened, mains, **asked):
        """The list answered: a corporation's, or their own when None."""
        answer = self.answer(**asked)
        view = "recruiter" if opened is None else "corporation"
        self.assertEqual(view, answer["view"])
        self.assertEqual(opened, answer["corporation_id"])
        self.assertEqual(
            [main.character_name for main in mains],
            [row["character_name"] for row in answer["recruits"]],
        )
        if opened is None:
            for row in answer["recruits"]:
                self.assertIsNone(row["recruited_by"])

    def test_a_superuser_who_is_a_ceo(self):
        self.make_superuser()
        self.ours.ceo = self.character(self.user, OURS, main=True)
        self.ours.save()
        other, _ = self.person("other")
        _, theirs = self.recruit("theirs", by=other)
        _, mine = self.recruit("mine", by=self.user, corporation_id=OURS_TOO)
        self.assert_list(OURS, [theirs])
        self.assert_list(None, [mine], mine=True)
        self.assert_list(None, [mine], corporation_id=OURS, mine=True)
        for mine_too in (None, True):
            with self.subTest(mine=mine_too):
                self.assertEqual(403, self.get(OURS_TOO, mine_too).status_code)

    def test_mine_with_a_corporation_and_leading_none(self):
        self.manage_applications()
        self.recruit("mine", by=self.user)
        self.assertEqual(403, self.get(OURS, mine=True).status_code)

    def test_180_days_decides_which_list_opens(self):
        minute = 1 / 1440
        self.lead(self.ours)
        self.move(self.user.eveplayer.primary_character, OURS, 500)
        self.manage_applications()
        _, theirs = self.recruit("theirs", applied=200, accepted=180 - minute)
        _, mine = self.recruit(
            "mine",
            by=self.user,
            corporation_id=OURS_TOO,
            applied=200,
            accepted=180 - minute,
        )
        self.assert_list(OURS, [theirs])
        EveCorporationApplication.objects.filter(corporation_id=OURS).update(
            updated_at=timezone.now() - timedelta(days=180 + minute)
        )
        self.assert_list(None, [mine])
        EveCorporationApplication.objects.update(
            updated_at=timezone.now() - timedelta(days=180 + minute)
        )
        self.assert_list(OURS, [])

    def test_their_main_moves_out_and_back(self):
        main = self.character(self.user, OURS, main=True)
        self.lead(self.ours)
        self.manage_applications()
        _, theirs = self.recruit("theirs")
        _, mine = self.recruit("mine", by=self.user, corporation_id=OURS_TOO)
        self.assert_list(OURS, [theirs])
        self.move(main, OUTSIDE, 2)
        self.assert_list(None, [mine])
        self.move(main, OURS, 1)
        self.assert_list(OURS, [theirs])

    def test_main_in_a_director_corporation_beside_their_ceo_one(self):
        main = self.character(self.user, OURS_TOO, main=True)
        self.ours.ceo = self.character(self.user, OURS)
        self.ours.save()
        self.ours_too.directors.add(main)
        self.manage_applications()
        _, first = self.recruit("first")
        self.assert_list(OURS_TOO, [])
        _, mine = self.recruit("mine", by=self.user, corporation_id=ASSOCIATE)
        self.assert_list(None, [mine])
        _, second = self.recruit("second", corporation_id=OURS_TOO)
        self.assert_list(OURS_TOO, [second])
        self.assert_list(OURS, [first], corporation_id=OURS)

    def test_their_mains_corporation_stops_being_ours(self):
        main = self.character(self.user, OURS, main=True)
        self.lead(self.ours, self.ours_too)
        self.manage_applications()
        _, mine = self.recruit("mine", by=self.user)
        self.recruit("theirs", corporation_id=OURS_TOO)
        for change in (
            {"alliance": None},
            {
                "alliance": self.ours_too.alliance,
                "ticker": HOLDING_CORPORATION_TICKER,
            },
        ):
            with self.subTest(change=change):
                EveCorporation.objects.filter(pk=self.ours.pk).update(**change)
                self.assertEqual(OURS, main.corporation_id)
                self.assert_list(None, [mine])
                self.assertEqual(403, self.get(OURS).status_code)
                self.assertEqual(403, self.get(OURS, mine=True).status_code)

    def test_mine_that_is_false_or_not_a_bool(self):
        self.lead(self.ours)
        self.recruit()
        self.assertEqual(self.answer(), self.answer(mine="false"))
        self.assertEqual(403, self.get(mine="1").status_code)
        for value in ("", "2", "abc", "null"):
            with self.subTest(value=value):
                self.assertEqual(422, self.get(mine=value).status_code)
        self.assertEqual(
            401, self.client.get(URL, {"mine": "true"}).status_code
        )


class RecruitsRowsEdgeTest(EdgeTestCase):
    def setUp(self):
        super().setUp()
        self.lead(self.ours, self.ours_too)

    def recruiter(self):
        """The signed-in pilot leads nothing and recruits."""
        self.ours.directors.clear()
        self.ours_too.directors.clear()
        self.manage_applications()

    def test_accepted_into_two_corporations(self):
        user, main = self.recruit("both", applied=60, accepted=58)
        second = self.application(
            user, corporation_id=OURS_TOO, applied=12, accepted=10
        )
        self.move(main, OURS, 50)
        self.move(main, OURS_TOO, 8)
        first_row, second_row = self.only(OURS), self.only(OURS_TOO)
        self.assertEqual("moved", first_row["status"])
        self.assertEqual("member", second_row["status"])
        self.assertEqual(second.pk, second_row["application_id"])

    def test_a_recruiter_accepted_one_pilot_into_two_corporations(self):
        self.recruiter()
        user, main = self.recruit(
            "both", by=self.user, applied=60, accepted=58
        )
        newest = self.application(
            user,
            by=self.user,
            corporation_id=OURS_TOO,
            applied=12,
            accepted=10,
        )
        self.move(main, OURS_TOO, 8)
        row = self.only()
        self.assertEqual(newest.pk, row["application_id"])
        self.assertEqual("member", row["status"])

    def test_two_recruiters_accepted_the_same_pilot(self):
        other, other_main = self.person("other")
        user, _ = self.recruit("again", by=self.user, applied=90, accepted=88)
        self.application(user, by=other, applied=12, accepted=10)
        self.assertEqual(
            other_main.character_name, self.only(OURS)["recruited_by"]
        )
        self.recruiter()
        self.assertEqual(1, len(self.rows()))

    def test_applying_again_keeps_the_earlier_accept(self):
        for status in ("pending", "rejected"):
            with self.subTest(status=status):
                user, _ = self.recruit(f"again {status}", applied=60)
                accepted = user.evecorporationapplication_set.get()
                self.application(user, status=status, applied=3, accepted=2)
                self.assertIn(
                    accepted.pk,
                    [row["application_id"] for row in self.rows(OURS)],
                )

    def test_the_newest_accept_is_not_the_newest_application(self):
        user, _ = self.recruit("slow", applied=90, accepted=5)
        slow = user.evecorporationapplication_set.get()
        self.application(user, applied=60, accepted=50)
        self.assertEqual(slow.pk, self.only(OURS)["application_id"])

    def test_a_minute_either_side_of_180_days(self):
        minute = 1 / 1440
        _, inside = self.recruit("in", applied=200, accepted=180 - minute)
        self.recruit("out", applied=200, accepted=180 + minute)
        self.assertEqual([inside.character_name], self.names(OURS))

    def test_accepted_on_the_site_a_moment_ago(self):
        self.recruit("earlier", accepted=1)
        user, main = self.person("new")
        application = self.application(user, status="pending")
        response = self.client.post(
            f"/api/applications/corporations/{OURS}/applications/"
            f"{application.pk}/accept",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code, response.content)
        row = self.rows(OURS)[0]
        self.assertEqual(main.character_name, row["character_name"])
        self.assertEqual("not_in_game", row["status"])
        self.assertEqual(
            self.user.eveplayer.primary_character.character_name,
            row["recruited_by"],
        )

    def test_a_recruiter_whose_main_has_no_name_yet(self):
        recruiter, main = self.person("recruiter-handle")
        EveCharacter.objects.filter(pk=main.pk).update(character_name="")
        self.recruit(by=recruiter)
        self.assertIsNone(self.only(OURS)["recruited_by"])
        self.assertNotIn("recruiter-handle", self.get(OURS).content.decode())

    def test_a_corporation_the_site_does_not_know(self):
        self.recruiter()
        _, main = self.recruit(by=self.user, corporation_id=777777)
        self.assertEqual("not_in_game", self.only()["status"])
        self.move(main, 777777, 20)
        self.assertEqual("member", self.only()["status"])

    def test_the_answer_holds_only_what_the_design_shows(self):
        recruiter, _ = self.person("recruiter-handle")
        user, _ = self.recruit(
            "pilot-handle",
            by=recruiter,
            description="my real name is",
            rejection_note="private note",
            discord_thread_id=424242424242,
        )
        DiscordUser.objects.create(
            id=9001, user=user, discord_tag="pilot-tag", nickname="nick-name"
        )
        content = self.get(OURS).content.decode()
        for private in (
            "pilot-handle",
            "recruiter-handle",
            "real name",
            "private note",
            "424242424242",
            "pilot-tag",
            "nick-name",
        ):
            self.assertNotIn(private, content)

    def test_many_corporations_cost_the_same_as_one(self):
        self.recruiter()
        self.review()

        def add(number, corporation_id):
            user, main = self.recruit(
                f"p{number}", by=self.user, corporation_id=corporation_id
            )
            self.move(main, OURS_TOO, 10)
            self.set_status(user, "trial")

        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.rows()
            return len(captured)

        add(0, OURS)
        self.rows()
        one = queries()
        for number in range(1, 13):
            add(number, (OURS, OURS_TOO, ASSOCIATE, OUTSIDE)[number % 4])
        self.assertEqual(one, queries())


class RecruitStatusEdgeTest(EdgeTestCase):
    def setUp(self):
        super().setUp()
        self.lead(self.ours, self.ours_too, self.associate)

    def test_came_from_another_of_ours_and_went_back(self):
        """They joined, then moved to another of ours: not "Left", though
        it is the corporation they applied from."""
        user, main = self.recruit()
        DiscordUser.objects.create(id=9001, user=user, discord_tag="p")
        self.move(main, OURS_TOO, 300)
        self.move(main, OURS, 28)
        self.move(main, OURS_TOO, 5)
        row = self.only(OURS)
        self.assertEqual("moved", row["status"])
        self.assertEqual("Ours Too", row["moved_to"])
        self.assertEqual("9001", row["discord_id"])

    def test_moved_and_then_left_us(self):
        user, main = self.recruit()
        DiscordUser.objects.create(id=9001, user=user, discord_tag="p")
        self.move(main, OURS, 28)
        self.move(main, OURS_TOO, 15)
        self.move(main, OUTSIDE, 4)
        row = self.only(OURS)
        self.assertEqual("left", row["status"])
        self.assertIsNone(row["moved_to"])
        self.assertIsNone(row["discord_id"])

    def test_moved_wins_over_trial_and_leave(self):
        for status in ("trial", "on_leave"):
            with self.subTest(status=status):
                user, main = self.recruit(f"moved {status}", accepted=9)
                self.move(main, OURS, 8)
                self.move(main, OURS_TOO, 5)
                self.set_status(user, status)
                row = {row["character_id"]: row for row in self.rows(OURS)}[
                    main.character_id
                ]
                self.assertEqual("moved", row["status"])
                self.assertIsNone(row["trial_day"])

    def test_leave_or_trial_outside_the_corporation(self):
        for status in ("trial", "on_leave"):
            with self.subTest(status=status):
                user, main = self.recruit(f"out {status}")
                self.set_status(user, status)
                rows = {row["character_id"]: row for row in self.rows(OURS)}
                self.assertEqual(
                    "not_in_game", rows[main.character_id]["status"]
                )
                self.move(main, OURS, 20)
                self.move(main, OUTSIDE, 3)
                rows = {row["character_id"]: row for row in self.rows(OURS)}
                self.assertEqual("left", rows[main.character_id]["status"])

    def test_an_alt_in_another_of_ours_is_not_moving(self):
        user, main = self.recruit()
        self.move(self.character(user), OURS_TOO, 10)
        self.assertEqual("not_in_game", self.only(OURS)["status"])
        self.move(main, OURS, 5)
        self.assertEqual("member", self.only(OURS)["status"])

    def test_the_main_left_and_an_alt_that_joined_stayed(self):
        user, main = self.recruit()
        self.move(self.character(user), OURS, 25)
        self.move(main, OURS, 28)
        self.move(main, OUTSIDE, 5)
        self.assertEqual("member", self.only(OURS)["status"])

    def test_an_alt_joined_and_left(self):
        user, _ = self.recruit()
        alt = self.character(user)
        self.move(alt, OURS, 25)
        self.move(alt, OUTSIDE, 5)
        self.assertEqual("left", self.only(OURS)["status"])

    def test_they_picked_another_main_after_joining(self):
        user, main = self.recruit()
        self.move(main, OURS, 25)
        new_main = self.character(user)
        self.make_main(user, new_main)
        row = self.only(OURS)
        self.assertEqual(new_main.character_name, row["character_name"])
        self.assertEqual("member", row["status"])

    def test_the_new_main_was_already_in_another_of_ours(self):
        user, main = self.recruit()
        self.move(main, OURS, 25)
        self.make_main(user, self.character(user, OURS_TOO, days=400))
        self.assertEqual("member", self.only(OURS)["status"])

    def test_an_alt_linked_by_its_token_joined(self):
        """joined.py accepts the application for such an alt, so the pilot
        can't still be "not in game"."""
        user, _ = self.person("legacy")
        self.application(user, status="pending", applied=20)
        alt = self.character(None)
        alt.token = Token.objects.create(
            user=user, character_id=alt.character_id
        )
        alt.save()
        self.move(alt, OURS, 10)
        self.assertEqual(1, len(accept_applications_of_members()))
        row = self.only(OURS)
        self.assertEqual("member", row["status"])
        self.assert_day(row["member_since"], 10)

    def test_accepted_by_joining_in_game(self):
        user, main = self.person("joiner")
        self.application(user, status="pending", applied=20)
        self.move(main, OURS, 10)
        accept_applications_of_members()
        row = self.only(OURS)
        self.assertEqual("member", row["status"])
        self.assertIsNone(row["recruited_by"])
        self.assert_day(row["member_since"], 10)

    def test_already_in_when_they_applied(self):
        _, main = self.recruit()
        self.move(main, OURS, 300)
        row = self.only(OURS)
        self.assertEqual("member", row["status"])
        self.assert_day(row["member_since"], 300)

    def test_back_from_leave_is_not_coming_off_trial(self):
        user, main = self.recruit()
        self.move(main, OURS, 28)
        self.status_change(user, "trial", "active", 20)
        self.status_change(user, "active", "on_leave", 10)
        self.status_change(user, "on_leave", "active", 2)
        self.set_status(user, "active")
        self.assert_day(self.only(OURS)["member_since"], 20)

    def test_made_active_straight_from_leave_taken_on_trial(self):
        user, main = self.recruit()
        self.move(main, OURS, 28)
        self.status_change(user, "trial", "on_leave", 10)
        self.status_change(user, "on_leave", "active", 2)
        self.set_status(user, "active")
        self.assert_day(self.only(OURS)["member_since"], 2)

    def test_leaving_the_alliance_is_not_coming_off_trial(self):
        """The main left; an alt that joined with it is still in."""
        for number, (before, reason) in enumerate(
            (
                ("trial", REASON_NO_LONGER_ALLIANCE),
                ("on_leave", REASON_NO_LONGER_ALLIANCE),
                ("trial", REASON_FIX_TRIAL_COMMAND),
            )
        ):
            with self.subTest(before=before, reason=reason):
                EveCorporationApplication.objects.all().delete()
                user, main = self.recruit(f"leaver{number}")
                self.move(self.character(user), OURS, 28)
                self.move(main, OURS, 28)
                self.move(main, OUTSIDE, 5)
                self.status_change(user, None, "trial", 28)
                if before == "on_leave":
                    self.status_change(user, "trial", "on_leave", 10)
                if reason == REASON_FIX_TRIAL_COMMAND:
                    # The command's save writes its own row first.
                    self.status_change(user, "trial", "active", 5)
                self.status_change(user, before, "active", 5)
                newest = UserCommunityStatusHistory.objects.latest("pk")
                UserCommunityStatusHistory.objects.filter(pk=newest.pk).update(
                    reason=reason
                )
                self.set_status(user, "active")
                row = self.only(OURS)
                self.assertEqual("member", row["status"])
                self.assert_day(row["member_since"], 28)

    def test_the_trial_day_in_each_group_of_the_review(self):
        user, main = self.recruit()
        self.move(main, OURS, 28)
        self.set_status(user, "trial")
        groups = ("approve", "too_early", "fail", "nudge", "hold")
        for day, group in enumerate(groups, start=11):
            with self.subTest(group=group):
                buckets = {name: [] for name in groups}
                buckets[group] = [{"user_id": user.pk, "alliance_days": day}]
                AllianceHealthSnapshot.objects.create(
                    payload={"hygiene": {"trial": {"buckets": buckets}}}
                )
                self.assertEqual(day, self.only(OURS)["trial_day"])

    def test_the_first_day_of_trial_and_no_history_yet(self):
        user, main = self.recruit(applied=1, accepted=0.5)
        self.move(main, OURS, 0, history=False)
        self.set_status(user, "trial")
        row = self.only(OURS)
        self.assertEqual("trial", row["status"])
        self.assertIsNotNone(row["trial_day"])
        self.assertIn(row["trial_day"], (0, 1))

    def test_an_empty_or_odd_review(self):
        user, main = self.recruit()
        self.move(main, OURS, 3)
        self.set_status(user, "trial")
        for payload in (
            {},
            {"hygiene": None},
            {"hygiene": {"trial": {}}},
            {"hygiene": {"trial": {"buckets": {"hold": None}}}},
        ):
            with self.subTest(payload=payload):
                AllianceHealthSnapshot.objects.create(payload=payload)
                self.assertEqual(3, self.only(OURS)["trial_day"])

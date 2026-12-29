"""The Recruits tab's endpoint (#4111): who may ask, which pilots are listed
and the one status each of them has."""

from datetime import datetime, timedelta

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.db.models import signals
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from alliance.models import AllianceHealthSnapshot
from app.test import TestCase
from applications.models import EveCorporationApplication
from discord.models import DiscordUser
from eveonline.constants import (
    HOLDING_CORPORATION_TICKER,
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
    EvePlayer,
)
from groups.models import UserCommunityStatus, UserCommunityStatusHistory

URL = "/api/applications/recruits"
OURS = 1001
OURS_TOO = 1002
ASSOCIATE = 1003
OUTSIDE = 1004


def ago(days):
    return timezone.now() - timedelta(days=days)


class RecruitsTestCase(TestCase):
    def setUp(self):
        for signal, sender, uid in (
            (
                signals.post_save,
                EveCharacter,
                "populate_eve_character_public_data",
            ),
            (
                signals.post_save,
                EveCorporation,
                "eve_corporation_post_save",
            ),
            (
                signals.post_save,
                EveCorporationApplication,
                "eve_corporation_application_post_save",
            ),
            (signals.pre_delete, DiscordUser, "discord_user_deleting"),
        ):
            signal.disconnect(sender=sender, dispatch_uid=uid)
        super().setUp()
        self.next_id = 5000
        alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID, name="FL33T"
        )
        associates = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID, name="BUILD"
        )
        self.ours = self._corporation(OURS, "Ours", alliance)
        self.ours_too = self._corporation(OURS_TOO, "Ours Too", alliance)
        self.associate = self._corporation(ASSOCIATE, "Associate", associates)
        self.outside = self._corporation(OUTSIDE, "Outside", None)

    def _corporation(self, corporation_id, name, alliance):
        return EveCorporation.objects.create(
            corporation_id=corporation_id,
            name=name,
            ticker=f"T{corporation_id}",
            alliance=alliance,
        )

    def _id(self):
        self.next_id += 1
        return self.next_id

    def character(self, user, corporation_id=OUTSIDE, days=900, main=False):
        character = EveCharacter.objects.create(
            character_id=self._id(),
            character_name=f"Pilot {self.next_id}",
            user=user,
            corporation_id=corporation_id,
        )
        self.stint(character, corporation_id, days)
        if main:
            EvePlayer.objects.update_or_create(
                user=user,
                defaults={
                    "primary_character": character,
                    "nickname": user.username,
                },
            )
        return character

    def stint(self, character, corporation_id, days):
        EveCharacterCorporationHistory.objects.create(
            character=character,
            record_id=self._id(),
            corporation_id=corporation_id,
            start_date=ago(days),
        )

    def move(self, character, corporation_id, days, history=True):
        """The character joined the corporation that many days ago."""
        EveCharacter.objects.filter(pk=character.pk).update(
            corporation_id=corporation_id
        )
        if history:
            self.stint(character, corporation_id, days)

    def person(self, name):
        user = User.objects.create(username=name)
        return user, self.character(user, main=True)

    def application(self, user, by=None, **fields):
        applied = fields.pop("applied", 32)
        accepted = fields.pop("accepted", 30)
        fields.setdefault("corporation_id", OURS)
        fields.setdefault("status", "accepted")
        application = EveCorporationApplication.objects.create(
            user=user, processed_by=by, **fields
        )
        EveCorporationApplication.objects.filter(pk=application.pk).update(
            created_at=ago(applied), updated_at=ago(accepted)
        )
        return application

    def recruit(self, name="recruit", **fields):
        """A pilot whose application was accepted, still outside."""
        user, main = self.person(name)
        self.application(user, **fields)
        return user, main

    def set_status(self, user, status):
        UserCommunityStatus.objects.bulk_create(
            [UserCommunityStatus(user=user, status=status)]
        )

    def promoted(self, user, days):
        row = UserCommunityStatusHistory.objects.create(
            user=user, from_status="trial", to_status="active"
        )
        UserCommunityStatusHistory.objects.filter(pk=row.pk).update(
            changed_at=ago(days)
        )

    def review(self, *rows):
        """The hourly alliance review, with these trial rows."""
        AllianceHealthSnapshot.objects.create(
            payload={"hygiene": {"trial": {"buckets": {"current": rows}}}}
        )

    def lead(self, *corporations):
        leader = EveCharacter.objects.filter(user=self.user).first()
        if leader is None:
            leader = self.character(self.user, main=True)
        for corporation in corporations:
            corporation.directors.add(leader)
        return leader

    def manage_applications(self, user=None):
        (user or self.user).user_permissions.add(
            Permission.objects.get(
                codename="change_evecorporationapplication",
                content_type__app_label="applications",
            )
        )

    def get(self, corporation_id=None, mine=None):
        asked = {"corporation_id": corporation_id, "mine": mine}
        return self.client.get(
            URL,
            {key: value for key, value in asked.items() if value is not None},
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def answer(self, corporation_id=None, mine=None):
        response = self.get(corporation_id, mine)
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def rows(self, corporation_id=None, mine=None):
        return self.answer(corporation_id, mine)["recruits"]

    def names(self, corporation_id=None, mine=None):
        return [
            row["character_name"] for row in self.rows(corporation_id, mine)
        ]

    def only(self, corporation_id=None, mine=None):
        rows = self.rows(corporation_id, mine)
        self.assertEqual(1, len(rows), rows)
        return rows[0]

    def assert_day(self, value, days):
        self.assertEqual(
            ago(days).date(), datetime.fromisoformat(value).date()
        )


class RecruitsAccessTest(RecruitsTestCase):
    def test_signed_out_is_refused(self):
        self.assertEqual(401, self.client.get(URL).status_code)

    def test_a_pilot_is_refused(self):
        self.character(self.user, OURS, main=True)
        self.recruit()
        self.assertEqual(403, self.get().status_code)
        self.assertEqual(403, self.get(OURS).status_code)
        self.assertEqual(403, self.get(mine=True).status_code)

    def test_a_director_sees_their_corporation(self):
        self.lead(self.ours)
        self.recruit("into ours")
        self.recruit("elsewhere", corporation_id=OURS_TOO)
        answer = self.answer()
        self.assertEqual("corporation", answer["view"])
        self.assertEqual(OURS, answer["corporation_id"])
        self.assertEqual(1, len(answer["recruits"]))

    def test_a_ceo_sees_their_corporation(self):
        self.ours.ceo = self.character(self.user, main=True)
        self.ours.save()
        self.recruit()
        self.assertEqual(1, len(self.rows()))

    def test_another_corporation_is_refused(self):
        self.lead(self.ours)
        self.recruit(corporation_id=OURS_TOO)
        self.assertEqual(403, self.get(OURS_TOO).status_code)
        self.assertEqual(403, self.get(999).status_code)

    def test_a_leader_of_two_starts_on_their_mains_and_can_pick(self):
        self.move(self.lead(self.ours, self.ours_too), OURS_TOO, 500)
        first, main = self.recruit("first", corporation_id=OURS)
        self.recruit("second", corporation_id=OURS_TOO)
        self.assertEqual(OURS_TOO, self.answer()["corporation_id"])
        self.assertEqual([main.character_name], self.names(OURS))
        self.assertEqual("first", first.username)

    def ceo_of(self, corporation, main_in=None):
        """Their main is in main_in; an alt is the CEO if that isn't the
        corporation."""
        if main_in == corporation.corporation_id:
            ceo = self.character(self.user, main_in, main=True)
        else:
            if main_in is not None:
                self.character(self.user, main_in, main=True)
            ceo = self.character(self.user, corporation.corporation_id)
        corporation.ceo = ceo
        corporation.save()
        self.manage_applications()

    def assert_opens_on_own(self, *mains):
        answer = self.answer()
        self.assertEqual("recruiter", answer["view"])
        self.assertIsNone(answer["corporation_id"])
        self.assertEqual(
            [main.character_name for main in mains],
            [row["character_name"] for row in answer["recruits"]],
        )
        for row in answer["recruits"]:
            self.assertIsNone(row["recruited_by"])

    def assert_opens_on(self, corporation_id, *mains):
        answer = self.answer()
        self.assertEqual("corporation", answer["view"])
        self.assertEqual(corporation_id, answer["corporation_id"])
        self.assertEqual(
            [main.character_name for main in mains],
            [row["character_name"] for row in answer["recruits"]],
        )

    def test_a_recruiter_with_an_empty_alt_corporation_opens_their_own(self):
        self.ceo_of(self.associate, main_in=OURS)
        other, _ = self.person("other")
        _, mine = self.recruit("mine", by=self.user)
        self.recruit("theirs", by=other)
        self.assert_opens_on_own(mine)

    def test_an_accept_into_the_alt_corporation_keeps_their_own_first(self):
        self.ceo_of(self.associate, main_in=OURS)
        _, mine = self.recruit("mine", by=self.user)
        self.recruit("into the alt's", corporation_id=ASSOCIATE)
        self.assert_opens_on_own(mine)

    def test_main_outside_and_accepted_nobody_opens_the_corporation(self):
        self.ceo_of(self.associate, main_in=OURS)
        self.recruit("into ours")
        self.recruit("long ago", by=self.user, applied=190, accepted=185)
        _, theirs = self.recruit("theirs", corporation_id=ASSOCIATE)
        self.assert_opens_on(ASSOCIATE, theirs)

    def test_neither_list_has_anyone_opens_the_corporation(self):
        self.ceo_of(self.associate, main_in=OURS)
        self.assert_opens_on(ASSOCIATE)

    def test_main_inside_a_corporation_with_recruits_opens_it(self):
        self.ceo_of(self.associate, main_in=ASSOCIATE)
        self.recruit("mine", by=self.user)
        _, theirs = self.recruit("theirs", corporation_id=ASSOCIATE)
        self.assert_opens_on(ASSOCIATE, theirs)

    def test_main_inside_an_empty_corporation_opens_their_own(self):
        self.ceo_of(self.associate, main_in=ASSOCIATE)
        _, mine = self.recruit("mine", by=self.user)
        self.assert_opens_on_own(mine)

    def test_main_inside_an_empty_corporation_and_accepted_nobody(self):
        self.ceo_of(self.associate, main_in=ASSOCIATE)
        self.recruit("into ours")
        self.assert_opens_on(ASSOCIATE)

    def test_no_main_opens_their_own(self):
        self.ceo_of(self.associate)
        self.recruit("into the alt's", corporation_id=ASSOCIATE)
        _, mine = self.recruit("mine", by=self.user, accepted=5)
        self.assert_opens_on_own(mine)

    def test_a_leader_of_several_opens_their_mains(self):
        self.ceo_of(self.associate, main_in=OURS_TOO)
        self.ours_too.directors.add(
            EveCharacter.objects.get(user=self.user, corporation_id=OURS_TOO)
        )
        self.recruit("mine", by=self.user)
        _, theirs = self.recruit("theirs", corporation_id=OURS_TOO)
        self.assert_opens_on(OURS_TOO, theirs)

    def test_the_corporation_they_pick_is_shown_even_when_empty(self):
        self.lead(self.ours)
        self.manage_applications()
        self.recruit(corporation_id=OURS_TOO, by=self.user)
        answer = self.answer(OURS)
        self.assertEqual("corporation", answer["view"])
        self.assertEqual([], answer["recruits"])
        self.assertEqual(403, self.get(OURS_TOO).status_code)

    def test_a_leader_of_two_picks_the_pilots_they_accepted(self):
        self.lead(self.ours, self.associate)
        self.manage_applications()
        _, first = self.recruit("first", by=self.user, accepted=5)
        _, second = self.recruit(
            "second", by=self.user, corporation_id=OURS_TOO, accepted=6
        )
        _, third = self.recruit("third", corporation_id=ASSOCIATE)
        self.assertEqual(
            [first.character_name, second.character_name],
            self.names(mine=True),
        )
        self.assertEqual("recruiter", self.answer(mine=True)["view"])
        self.assertEqual([first.character_name], self.names(OURS))
        self.assertEqual([third.character_name], self.names(ASSOCIATE))

    def test_their_own_list_is_shown_even_when_empty(self):
        self.lead(self.ours)
        self.manage_applications()
        self.recruit("into ours")
        answer = self.answer(mine=True)
        self.assertEqual("recruiter", answer["view"])
        self.assertEqual([], answer["recruits"])

    def test_a_leader_who_does_not_manage_applications(self):
        self.lead(self.associate)
        self.recruit("accepted before", by=self.user)
        answer = self.answer()
        self.assertEqual("corporation", answer["view"])
        self.assertEqual([], answer["recruits"])
        self.assertEqual(403, self.get(mine=True).status_code)
        self.assertEqual(403, self.get(ASSOCIATE, mine=True).status_code)

    def test_a_director_outside_the_alliance_is_refused(self):
        self.lead(self.outside)
        self.recruit(corporation_id=OUTSIDE)
        self.assertEqual(403, self.get().status_code)
        self.assertEqual(403, self.get(OUTSIDE).status_code)

    def test_the_holding_corporation_is_refused(self):
        EveCorporation.objects.filter(pk=self.ours.pk).update(
            ticker=HOLDING_CORPORATION_TICKER
        )
        self.lead(self.ours)
        self.assertEqual(403, self.get(OURS).status_code)

    def test_a_recruiter_sees_only_the_pilots_they_accepted(self):
        self.manage_applications()
        self.character(self.user, main=True)
        other, _ = self.person("other")
        _, mine = self.recruit("mine", by=self.user)
        self.recruit("theirs", by=other)
        self.recruit("nobody's")
        answer = self.answer()
        self.assertEqual("recruiter", answer["view"])
        self.assertIsNone(answer["corporation_id"])
        self.assertEqual(
            [mine.character_name],
            [row["character_name"] for row in answer["recruits"]],
        )
        self.assertIsNone(answer["recruits"][0]["recruited_by"])
        self.assertEqual(answer, self.answer(mine=True))

    def test_a_recruiter_cannot_ask_for_a_corporation(self):
        self.manage_applications()
        self.assertEqual(403, self.get(OURS).status_code)

    def test_a_superuser_sees_only_their_own_accepts(self):
        self.make_superuser()
        self.recruit()
        self.assertEqual("recruiter", self.answer()["view"])
        self.assertEqual([], self.rows())


class RecruitsRowsTest(RecruitsTestCase):
    def setUp(self):
        super().setUp()
        self.lead(self.ours)

    def test_nobody_yet(self):
        self.assertEqual([], self.rows())

    def test_only_accepted_applications(self):
        self.recruit("pending", status="pending")
        self.recruit("rejected", status="rejected", by=self.user)
        self.assertEqual([], self.rows())

    def test_the_last_180_days(self):
        _, inside = self.recruit("inside", applied=179, accepted=179)
        self.recruit("outside", applied=181, accepted=181)
        self.assertEqual([inside.character_name], self.names())

    def test_the_accept_counts_not_the_application(self):
        _, slow = self.recruit("slow", applied=200, accepted=20)
        _, quick = self.recruit("quick", applied=26, accepted=25)
        self.assertEqual(
            [slow.character_name, quick.character_name], self.names()
        )

    def test_accepted_twice_is_one_row(self):
        user, _ = self.recruit("again", applied=90, accepted=88)
        newest = self.application(user, applied=12, accepted=10)
        self.assertEqual(newest.pk, self.only()["application_id"])

    def test_who_pressed_accept(self):
        recruiter, main = self.person("recruiter")
        DiscordUser.objects.create(
            id=700000000000000001, user=recruiter, discord_tag="r"
        )
        self.recruit(by=recruiter)
        self.assertEqual(main.character_name, self.only()["recruited_by"])
        self.assertNotIn("700000000000000001", self.get().content.decode())

    def test_nobody_recorded(self):
        self.recruit()
        self.assertIsNone(self.only()["recruited_by"])

    def test_the_recruiters_account_was_deleted(self):
        recruiter, _ = self.person("recruiter")
        self.recruit(by=recruiter)
        recruiter.delete()
        self.assertIsNone(self.only()["recruited_by"])

    def test_a_recruiter_without_a_main_is_not_recorded(self):
        self.recruit(by=User.objects.create(username="discord_handle"))
        self.assertIsNone(self.only()["recruited_by"])

    def test_a_pilot_without_a_main(self):
        self.application(User.objects.create(username="discord_handle"))
        row = self.only()
        self.assertIsNone(row["character_name"])
        self.assertNotIn("discord_handle", self.get().content.decode())
        self.assertIsNone(row["character_id"])
        self.assertEqual("not_in_game", row["status"])

    def test_the_discord_id_is_text(self):
        user, _ = self.recruit()
        self.assertIsNone(self.only()["discord_id"])
        DiscordUser.objects.create(
            id=900000000000000123, user=user, discord_tag="p"
        )
        self.assertEqual("900000000000000123", self.only()["discord_id"])

    def test_no_discord_id_once_they_left(self):
        user, main = self.recruit()
        DiscordUser.objects.create(id=9001, user=user, discord_tag="p")
        self.move(main, OURS, 28)
        self.move(main, OUTSIDE, 5)
        row = self.only()
        self.assertEqual("left", row["status"])
        self.assertIsNone(row["discord_id"])

    def _pilots(self, count, by):
        for number in range(count):
            user, main = self.recruit(f"p{by.pk}-{number}", by=by)
            self.character(user)
            self.move(main, OURS, 20)
            self.set_status(user, "trial")

    def _pilots_more(self, count):
        for number in range(count):
            user, main = self.recruit(f"more{number}", by=self.user)
            self.move(main, OURS, 20)
            self.set_status(user, "trial")

    def _queries(self):
        with CaptureQueriesContext(connection) as queries:
            count = len(self.rows())
        return count, len(queries)

    def test_the_corporation_view_costs_the_same_for_many(self):
        self.review()
        self._pilots(1, self.user)
        self.rows()  # the feature cache loads on the first call
        one = self._queries()
        self._pilots(29, self.user_two())
        self.assertEqual((1, 17), one)
        self.assertEqual((30, 17), self._queries())

    def test_the_recruiter_view_costs_the_same_for_many(self):
        self.ours.directors.clear()
        self.manage_applications()
        self.review()
        self._pilots(1, self.user)
        self.rows()
        one = self._queries()
        self._pilots_more(29)
        self.assertEqual((1, 17), one)
        self.assertEqual((30, 17), self._queries())

    def test_opening_on_their_own_list_costs_the_same_for_many(self):
        self.ours.directors.clear()
        self.lead(self.associate)
        self.manage_applications()
        self.review()
        self._pilots(1, self.user)
        self.rows()
        one, cost = self._queries()
        self._pilots_more(29)
        self.assertEqual((1, 30), (one, len(self.rows())))
        self.assertEqual((30, cost), self._queries())

    def user_two(self):
        return self.person("second recruiter")[0]


class RecruitStatusTest(RecruitsTestCase):
    def setUp(self):
        super().setUp()
        self.lead(self.ours, self.ours_too, self.associate)

    def test_not_in_game_yet(self):
        self.recruit()
        row = self.only(OURS)
        self.assertEqual("not_in_game", row["status"])
        for field in ("trial_day", "member_since", "moved_to"):
            self.assertIsNone(row[field])

    def test_the_trial_day_is_the_reviews(self):
        user, main = self.recruit()
        self.move(main, OURS, 28)
        self.set_status(user, "trial")
        self.review({"user_id": user.pk, "alliance_days": 9})
        row = self.only(OURS)
        self.assertEqual(("trial", 9), (row["status"], row["trial_day"]))

    def test_the_trial_day_before_the_first_review(self):
        user, main = self.recruit()
        self.move(main, OURS, 3)
        self.set_status(user, "trial")
        self.assertEqual(3, self.only(OURS)["trial_day"])

    def test_the_review_does_not_know_the_day(self):
        user, main = self.recruit()
        self.move(main, OURS, 3)
        self.set_status(user, "trial")
        self.review({"user_id": user.pk, "alliance_days": None})
        self.assertEqual(3, self.only(OURS)["trial_day"])

    def test_on_leave(self):
        user, main = self.recruit()
        self.move(main, OURS, 28)
        self.set_status(user, "on_leave")
        self.assertEqual("on_leave", self.only(OURS)["status"])

    def test_a_member_since_they_were_promoted(self):
        user, main = self.recruit()
        self.move(main, OURS, 28)
        self.set_status(user, "active")
        self.promoted(user, 6)
        row = self.only(OURS)
        self.assertEqual("member", row["status"])
        self.assert_day(row["member_since"], 6)

    def test_a_member_who_transferred_in_since_they_joined(self):
        user, main = self.recruit()
        self.move(main, OURS_TOO, 300)
        self.move(main, OURS, 28)
        self.set_status(user, "active")
        self.promoted(user, 200)
        self.assert_day(self.only(OURS)["member_since"], 28)

    def test_an_associate_has_no_trial(self):
        user, main = self.recruit(corporation_id=ASSOCIATE)
        self.move(main, ASSOCIATE, 28)
        self.set_status(user, "trial")
        self.promoted(user, 6)
        row = self.only(ASSOCIATE)
        self.assertEqual("member", row["status"])
        self.assert_day(row["member_since"], 28)

    def test_moved_to_another_of_ours(self):
        user, main = self.recruit()
        self.character(user, OURS, days=28)  # an alt left behind
        self.move(main, OURS, 28)
        self.move(main, OURS_TOO, 5)
        row = self.only(OURS)
        self.assertEqual("moved", row["status"])
        self.assertEqual("Ours Too", row["moved_to"])

    def test_went_straight_to_another_of_ours(self):
        _, main = self.recruit()
        self.move(main, ASSOCIATE, 5)
        self.assertEqual("Associate", self.only(OURS)["moved_to"])

    def test_moved_before_the_history_arrives(self):
        _, main = self.recruit()
        self.move(main, OURS, 28)
        self.move(main, OURS_TOO, 0, history=False)
        self.assertEqual("moved", self.only(OURS)["status"])

    def test_already_in_another_of_ours_when_they_applied(self):
        _, main = self.recruit()
        self.move(main, OURS_TOO, 300)
        self.assertEqual("not_in_game", self.only(OURS)["status"])

    def test_left(self):
        _, main = self.recruit()
        self.move(main, OURS, 28)
        self.move(main, OUTSIDE, 5)
        self.assertEqual("left", self.only(OURS)["status"])

    def test_already_in_when_they_applied_and_left_since(self):
        _, main = self.recruit()
        self.move(main, OURS, 300)
        self.move(main, OUTSIDE, 5)
        self.assertEqual("left", self.only(OURS)["status"])

    def test_left_before_they_applied(self):
        _, main = self.recruit()
        self.move(main, OURS, 300)
        self.move(main, OUTSIDE, 200)
        self.assertEqual("not_in_game", self.only(OURS)["status"])

    def test_left_and_came_back(self):
        _, main = self.recruit()
        self.move(main, OURS, 28)
        self.move(main, OUTSIDE, 15)
        self.move(main, OURS, 4)
        row = self.only(OURS)
        self.assertEqual("member", row["status"])
        self.assert_day(row["member_since"], 4)

    def test_joined_with_another_character(self):
        user, _ = self.recruit()
        self.move(self.character(user), OURS, 20)
        row = self.only(OURS)
        self.assertEqual("member", row["status"])
        self.assert_day(row["member_since"], 20)

    def test_an_alt_parked_there_before_is_not_joining(self):
        user, _ = self.recruit()
        self.character(user, OURS, days=400)
        self.assertEqual("not_in_game", self.only(OURS)["status"])

    def test_joined_and_the_history_is_late(self):
        _, main = self.recruit()
        self.move(main, OURS, 0, history=False)
        row = self.only(OURS)
        self.assertEqual("member", row["status"])
        self.assert_day(row["member_since"], 30)

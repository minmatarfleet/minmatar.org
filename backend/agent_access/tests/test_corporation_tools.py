"""Corporations, changed by an assistant as on the site (#3850): the same
people, and nothing done that a person has to approve."""

from unittest import mock

from django.contrib.auth.models import Group, Permission
from django.utils import timezone

from agent_access.models import AgentChange, AgentPilotCall
from agent_access.pilot import ALL_TOOLS
from agent_access.refusals import FITTING_VALUE, ONE_TARGET, SITE
from agent_access.tests.test_tribe_member_tools import TribeToolCase
from applications.models import (
    CorporationRequirement,
    EveCorporationApplication,
)
from eveonline.models import EveCorporation, EvePlayer
from exits.models import Departure, RejoinFlag
from groups.helpers.feature_access import clear_feature_cache
from groups.models import UserCommunityStatus
from recruitment.models import ScoutOutreach
from reddit.models import RedditPostTemplate

CORP, OTHER = 98000001, 98000200


class CorporationCase(TribeToolCase):
    """`self.ceo` and `self.director` run `self.corp`; `self.pilot` has no
    corporation."""

    def setUp(self):
        super().setUp()
        self.ceo = self.member("ceo")
        self.corp = self.corporation(CORP, ceo=self.ceo)
        self.main_in(self.ceo, 9301, CORP)
        self.director = self.member("director")
        self.main_in(self.director, 9302, CORP)
        self.add_director(self.corp, self.director, 9303)
        self.other = self.corporation(OTHER)
        self.on_queue = mock.patch("celery.app.task.Task.apply_async").start()

    def args(self, action=None, /, **more):
        found = {"corporation_id": CORP, **more}
        return {**found, "action": action} if action else found

    def member_of(self, name="wing", character_id=9400, status="active"):
        user = self.member(name)
        self.main_in(user, character_id, CORP)
        self.set_status(user, status)
        return user

    def status_of(self, user):
        return UserCommunityStatus.objects.get(user=user).status

    def not_offered(self, user, tool, **args):
        self.as_user(user)
        reply = self.call_tool(self.key, tool, args).json()
        self.assertIn("error", reply)


class ApplyTest(CorporationCase):
    TOOL = "apply_to_corporation"
    WORDS = "I fly logi in the evenings."

    def test_it_is_sent_once_the_pilot_approves(self):
        request = self.file(
            self.TOOL, **self.args("apply", application=self.WORDS)
        )
        self.assertFalse(EveCorporationApplication.objects.exists())
        self.assertIn(self.WORDS, request.changes.get().new)
        self.assertEqual(404, self.approve(request, self.ceo))
        self.assertEqual(200, self.approve(request, self.pilot))
        row = EveCorporationApplication.objects.get()
        self.assertEqual(
            (self.pilot, CORP, self.WORDS),
            (row.user, row.corporation_id, row.description),
        )

    def test_what_the_site_refuses_is_refused_before_asking(self):
        EveCorporation.objects.filter(corporation_id=OTHER).update(
            recruitment_active=False
        )
        self.refused(
            FITTING_VALUE,
            self.TOOL,
            corporation_id=OTHER,
            action="apply",
            application=self.WORDS,
        )
        EveCorporationApplication.objects.create(
            user=self.pilot, corporation_id=OTHER, description="x"
        )
        text = self.refused(
            FITTING_VALUE,
            self.TOOL,
            **self.args("apply", application=self.WORDS),
        )
        self.assertIn("already have an open application", text)

    def test_an_unmet_requirement_needs_the_pilots_word(self):
        CorporationRequirement.objects.create(
            corporation=self.corp,
            kind="skill_points",
            params={"minimum": 50_000_000},
            importance="required",
        )
        unmet = mock.Mock(text="50M skill points")
        with mock.patch(
            "agent_access.corporation_people_tools.apply_blockers",
            return_value=[unmet],
        ):
            args = self.args("apply", application=self.WORDS)
            text = self.refused(FITTING_VALUE, self.TOOL, **args)
            self.assertIn("50M skill points", text)
            preview = self.preview(self.TOOL, **args, apply_anyway=True)
        self.assertIn("50M skill points", preview["after"])


class DeclineTest(CorporationCase):
    TOOL = "decline_corporation_application"

    def setUp(self):
        super().setUp()
        self.application = EveCorporationApplication.objects.create(
            user=self.pilot, corporation_id=CORP, description="Hello"
        )
        self.as_user(self.ceo)

    def named(self, action, **more):
        return self.args(action, pilot="Pilot 9100", **more)

    def test_decline_keeps_the_reason_for_reviewers(self):
        self.save(
            self.TOOL,
            **self.named("decline", decline_reason="no_reply", note="Twice"),
        )
        self.application.refresh_from_db()
        self.assertEqual(
            ("rejected", "no_reply", "Twice"),
            (
                self.application.status,
                self.application.rejection_reason,
                self.application.rejection_note,
            ),
        )

    def test_pass_on_moves_it(self):
        self.change(
            self.TOOL, **self.named("pass_on", to_corporation=f"Corp {OTHER}")
        )
        self.application.refresh_from_db()
        self.assertEqual(
            (OTHER, "pending"),
            (self.application.corporation_id, self.application.status),
        )

    def test_only_people_who_review_it(self):
        self.not_offered(self.pilot, self.TOOL, **self.named("decline"))
        chief = self.member("other_ceo")
        self.corporation(98000400, ceo=chief)
        self.as_user(chief)
        self.refused(
            FITTING_VALUE,
            self.TOOL,
            **self.named("decline", decline_reason="other"),
        )

    def test_no_tool_accepts_an_applicant(self):
        for tool in ALL_TOOLS.values():
            verbs = tool.definition["inputSchema"].get("properties", {})
            if tool.area == "corporations":
                self.assertNotIn(
                    "accept", verbs.get("action", {}).get("enum", [])
                )


class MemberTest(CorporationCase):
    def test_a_trial_ends(self):
        wing = self.member_of(status="trial")
        args = self.args("end_trial", member="Pilot 9400")
        self.as_user(self.director)
        self.change("promote_trial_member", **args)
        self.assertEqual("active", self.status_of(wing))
        self.refused(FITTING_VALUE, "promote_trial_member", **args)

    def test_the_people_team_changes_no_member(self):
        wing = self.member_of(status="trial")
        people = self.member("people")
        people.groups.add(Group.objects.get_or_create(name="People Team")[0])
        self.not_offered(
            people,
            "promote_trial_member",
            **self.args("end_trial", member="Pilot 9400"),
        )
        self.assertEqual("trial", self.status_of(wing))
        self.not_offered(
            people,
            "change_pilot_leave",
            **self.args("on_leave", member="Pilot 9400"),
        )

    def test_an_executor_ends_a_trial_in_any_corporation(self):
        wing = self.member_of(status="trial")
        executor = self.member("executor")
        self.make_executor(self.corporation(98000177, ceo=executor))
        self.as_user(executor)
        self.change(
            "promote_trial_member",
            **self.args("end_trial", member="Pilot 9400"),
        )
        self.assertEqual("active", self.status_of(wing))

    def test_a_pilot_with_no_main_is_refused_before_the_preview(self):
        wing = self.member_of(status="trial")
        EvePlayer.objects.filter(user=wing).update(primary_character=None)
        self.as_user(self.director)
        self.refused(
            FITTING_VALUE,
            "promote_trial_member",
            **self.args("end_trial", member="Pilot 9400"),
        )

    def test_nobody_ends_their_own_trial(self):
        self.set_status(self.director, "trial")
        self.as_user(self.director)
        reply = self.result(
            "promote_trial_member",
            **self.args("end_trial", member="Pilot 9302"),
        )[1]
        if not reply["isError"]:
            args = self.args("end_trial", member="Pilot 9302")
            preview = self.preview("promote_trial_member", **args)
            self.refused(
                SITE,
                "promote_trial_member",
                **args,
                **self.confirmed(preview),
            )
        self.assertEqual("trial", self.status_of(self.director))

    def test_the_ceo_puts_on_leave_and_brings_back(self):
        wing = self.member_of()
        self.as_user(self.ceo)
        for action, status in (("on_leave", "on_leave"), ("back", "active")):
            self.change(
                "change_pilot_leave", **self.args(action, member="Pilot 9400")
            )
            self.assertEqual(status, self.status_of(wing))

    def test_a_director_cannot_put_on_leave_as_on_the_site(self):
        wing = self.member_of()
        self.as_user(self.director)
        self.refused(
            FITTING_VALUE,
            "change_pilot_leave",
            **self.args("on_leave", member="Pilot 9400"),
        )
        self.assertEqual("active", self.status_of(wing))

    def test_alumni_come_back_on_the_site_only(self):
        self.member_of(status="alumni")
        self.as_user(self.ceo)
        self.refused(
            FITTING_VALUE,
            "change_pilot_leave",
            **self.args("back", member="Pilot 9400"),
        )

    def test_a_member_of_another_corporation_is_not_found(self):
        stranger = self.member("stranger")
        self.main_in(stranger, 9500, OTHER)
        self.as_user(self.ceo)
        text = self.refused(
            ONE_TARGET,
            "change_pilot_leave",
            **self.args("on_leave", member="Pilot 9500"),
        )
        self.assertNotIn("(9500)", text)

    def test_the_ceo_approves_alumni(self):
        wing = self.member_of()
        self.as_user(self.director)
        request = self.file(
            "make_alumni",
            **self.args(
                "make_alumni", member="Pilot 9400", write_up="Moved on, o7"
            ),
        )
        self.assertEqual("active", self.status_of(wing))
        self.assertEqual(404, self.approve(request, self.pilot))
        # The site keeps this for the CEO: a director's approval does nothing.
        self.approve(request, self.director)
        self.assertEqual("active", self.status_of(wing))
        self.assertEqual(200, self.approve(request, self.ceo))
        self.assertEqual("alumni", self.status_of(wing))


class DepartureTest(CorporationCase):
    TOOL = "answer_departures"

    def setUp(self):
        super().setUp()
        self.gone = self.departure(9600)
        self.as_user(self.ceo)

    def departure(self, character_id):
        user = self.member(f"gone{character_id}")
        self.character(user, character_id)
        now = timezone.now()
        return Departure.objects.create(
            corporation=self.corp,
            character_id=character_id,
            user=user,
            first_missing_at=now,
            status="confirmed",
            confirmed_at=now,
            kind="exit",
        )

    def named(self, why="left", **more):
        return self.args(pilot="Pilot 9600", why=why, **more)

    def test_the_ceo_says_why(self):
        self.change(self.TOOL, **self.named("kicked_inactive", note="Quiet"))
        self.gone.refresh_from_db()
        self.assertEqual(
            ("kicked_inactive", True, "Quiet"),
            (self.gone.reason, self.gone.can_rejoin, self.gone.note),
        )
        self.assertFalse(RejoinFlag.objects.exists())
        # A new reason keeps the note that was there.
        self.change(self.TOOL, **self.named("left"))
        self.gone.refresh_from_db()
        self.assertEqual(("left", "Quiet"), (self.gone.reason, self.gone.note))

    def test_a_pilot_who_cannot_rejoin_is_left_alone(self):
        Departure.objects.filter(pk=self.gone.pk).update(
            reason="kicked_other", can_rejoin=False, note="Theft"
        )
        self.refused(FITTING_VALUE, self.TOOL, **self.named("left"))
        self.gone.refresh_from_db()
        self.assertFalse(self.gone.can_rejoin)

    def test_a_director_is_not_offered_it(self):
        self.not_offered(self.director, self.TOOL, **self.named())

    def test_another_ceo_is_refused(self):
        chief = self.member("other_ceo")
        self.corporation(98000400, ceo=chief)
        self.as_user(chief)
        self.refused(SITE, self.TOOL, **self.named())


class PageTest(CorporationCase):
    TOOL = "change_corporation_page"

    def setUp(self):
        super().setUp()
        self.as_user(self.director)

    def saved(self):
        self.corp.refresh_from_db()
        return self.corp

    def test_words_are_saved_and_the_old_ones_kept(self):
        EveCorporation.objects.filter(pk=self.corp.pk).update(
            introduction="Old line"
        )
        self.change(self.TOOL, **self.args("headline", value="We fly small"))
        self.assertEqual("We fly small", self.saved().introduction)
        self.assertEqual(
            {"introduction": "Old line"}, AgentChange.objects.latest("pk").old
        )
        self.change(self.TOOL, **self.args("about", value="# Us"))
        self.assertEqual("# Us", self.saved().biography)
        self.assertEqual("We fly small", self.corp.introduction)

    def test_what_members_counts(self):
        self.change(self.TOOL, **self.args("members_count", value="mining"))
        self.assertEqual("mining", self.saved().activity_focus)

    def test_the_forum_link(self):
        url = "https://forums.eveonline.com/t/us/12345"
        with mock.patch(
            "recruitment.forum_posts.fetch_topic", return_value=None
        ):
            self.save(self.TOOL, **self.args("forum_link", value=url))
        args = self.args("forum_link", value="")
        self.refused(FITTING_VALUE, self.TOOL, **args)

    def test_only_its_own_leaders(self):
        chief = self.member("other_ceo")
        self.corporation(98000400, ceo=chief)
        self.as_user(chief)
        for tool, args in (
            (self.TOOL, self.args("headline", value="Mine now")),
            ("refresh_corporation", self.args("refresh")),
            (
                "change_corporation_requirement",
                self.args("topics", topics="Why us?"),
            ),
            (
                "change_corporation_reddit_post",
                self.args("change_words", title="T", text="x"),
            ),
        ):
            with self.subTest(tool):
                self.refused(FITTING_VALUE, tool, **args)

    def test_refresh_asks_eve_once(self):
        with mock.patch(
            "agent_access.corporation_page_tools."
            "refresh_corporation_on_request.cooling_down",
            return_value=False,
        ):
            self.save("refresh_corporation", **self.args("refresh"))
        self.assertTrue(self.on_queue.called)
        with mock.patch(
            "agent_access.corporation_page_tools."
            "refresh_corporation_on_request.cooling_down",
            return_value=True,
        ):
            self.refused(
                FITTING_VALUE, "refresh_corporation", **self.args("refresh")
            )


class RequirementTest(CorporationCase):
    TOOL = "change_corporation_requirement"

    def setUp(self):
        super().setUp()
        self.as_user(self.ceo)

    def rule(self):
        return CorporationRequirement.objects.get()

    def test_a_rule_is_added_and_edited(self):
        self.change(
            self.TOOL,
            **self.args("add", kind="kills", months=6, active_months=3),
        )
        self.assertEqual({"months": 6, "active_months": 3}, self.rule().params)
        self.assertEqual("preferred", self.rule().importance)
        self.change(
            self.TOOL,
            **self.args(
                "edit",
                requirement_id=self.rule().pk,
                active_months=5,
                importance="required",
            ),
        )
        self.assertEqual({"months": 6, "active_months": 5}, self.rule().params)
        self.assertEqual("required", self.rule().importance)

    def test_a_ship_rule_by_role(self):
        self.change(
            self.TOOL,
            **self.args("add", kind="ships", role="logi", level="can_fly"),
        )
        self.assertEqual("capability", self.rule().params["target"])

    def test_mistakes_are_refused(self):
        for more in (
            {},
            {"kind": "kills", "months": 2, "active_months": 9},
            {"kind": "ships"},
            {"kind": "prime_time", "timezones": "MARS"},
        ):
            AgentPilotCall.objects.all().delete()
            with self.subTest(more):
                self.refused(
                    FITTING_VALUE, self.TOOL, **self.args("add", **more)
                )
        self.assertFalse(CorporationRequirement.objects.exists())

    def test_interview_topics(self):
        self.change(
            self.TOOL,
            **self.args("topics", topics="- Why us?\n- Which timezone?"),
        )
        self.corp.refresh_from_db()
        self.assertEqual(
            "- Why us?\n- Which timezone?", self.corp.requirements
        )


class RedditTest(CorporationCase):
    TOOL = "change_corporation_reddit_post"

    def setUp(self):
        super().setUp()
        self.as_user(self.ceo)

    def words(self, title="Join us", text="We fly small"):
        return self.args("change_words", title=title, text=text)

    def test_approved_words_stay_until_a_superuser_reads_the_new_ones(self):
        post = RedditPostTemplate.objects.create(
            corporation=self.corp, title="Old", content="Old", approved=True
        )
        self.change(self.TOOL, **self.words())
        post.refresh_from_db()
        self.assertEqual(("Old", True), (post.title, post.approved))
        change = post.change_requests.get()
        self.assertEqual(("Join us", "pending"), (change.title, change.status))

    def test_a_first_post_is_not_approved(self):
        self.change(self.TOOL, **self.words())
        self.assertFalse(RedditPostTemplate.objects.get().approved)

    def test_a_post_sent_by_hand_is_changed_on_the_site(self):
        RedditPostTemplate.objects.create(
            corporation=self.corp,
            title="Old",
            content="Old",
            delivery_method=RedditPostTemplate.DISCORD_REMINDER,
        )
        self.refused(FITTING_VALUE, self.TOOL, **self.words())


class ScoutTest(CorporationCase):
    TOOL = "track_scout_reply"
    ARGS = {
        "action": "track",
        "place": "evejobs",
        "thread_url": "https://www.reddit.com/r/evejobs/comments/abc/x/",
    }

    def test_a_scout_gets_the_link_once(self):
        self.pilot.user_permissions.add(
            Permission.objects.get(codename="add_scoutoutreach")
        )
        clear_feature_cache()
        self.as_user(self.pilot)
        data = self.save(self.TOOL, **self.ARGS, pilot="Vera")
        row = ScoutOutreach.objects.get(thread_url=self.ARGS["thread_url"])
        self.assertIn(f"/go/{row.code}/", data["now"])
        self.assertEqual("Vera", row.prospect)
        text = self.refused(FITTING_VALUE, self.TOOL, **self.ARGS)
        self.assertIn(row.code, text)

    def test_a_ceo_without_the_right_is_not_offered_it(self):
        self.not_offered(self.ceo, self.TOOL, **self.ARGS)

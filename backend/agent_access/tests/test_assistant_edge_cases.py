"""Edge cases that try to break the right-away assistant tools (#3850)."""

from datetime import timedelta
from unittest import mock

from django.utils import timezone

from agent_access import help_ticket_tools
from agent_access.models import (
    AgentArea,
    AgentAreaSwitch,
    AgentPilotCall,
)
from agent_access.tests.test_change_tools import ChangeCase
from creators.models import CreatorAccount, CreatorItem
from discord.models import DiscordUser
from eveonline.models import FwPayoutEventCode
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import UserAffiliation
from help_tickets.models import (
    HelpRequestCategory,
    HelpTicket,
    HelpTicketPanel,
)
from learning.mentors import availability as avail
from learning.models import (
    Certificate,
    CertificateLearning,
    ContentKind,
    Learning,
    MentorClass,
    MentorClassTeacher,
    MentorProfile,
    MentorRequest,
)
from posts.models import EvePost, EveTag
from taskboard.models import Project

PING = "Hello @everyone and <@123456789012345678>"
FOREIGN = "Join at https://evil.example.com/free"


class EdgeCase(ChangeCase):
    def setUp(self):
        super().setUp()
        SyncCommand().handle()
        clear_feature_cache()
        patch = mock.patch("learning.mentors.service._dm")
        self.told = patch.start()
        self.addCleanup(patch.stop)

    def reply(self, tool, args):
        # One mistake at a time, or the tool would pause.
        AgentPilotCall.objects.all().delete()
        response = self.call_tool(self.key, tool, args)
        if response.status_code in (401, 403):
            return {"error": {"message": f"HTTP {response.status_code}"}}
        return response.json()

    def blocked(self, tool, /, **args):
        """Refused at the preview, or else at the save."""
        reply = self.reply(tool, args)
        result = reply.get("result")
        if result and not result["isError"]:
            preview = result["structuredContent"]
            reply = self.reply(tool, {**args, **self.confirmed(preview)})
            result = reply.get("result")
        return self.no(reply, tool, args)

    def no(self, reply, tool, args):
        if "error" in reply:
            return reply["error"]["message"]
        result = reply["result"]
        self.assertTrue(result["isError"], f"{tool} {args} was let through")
        text = result["content"][0]["text"]
        self.assertTrue(text.startswith("Refused:"), text)
        return text

    def late(self, tool, preview, /, **args):
        """The second call of an earlier preview is refused."""
        call = {**args, **self.confirmed(preview)}
        return self.no(self.reply(tool, call), tool, args)

    def superuser_pilot(self):
        self.pilot.is_superuser = True
        self.pilot.save()

    def leave_alliance(self):
        UserAffiliation.objects.filter(user=self.pilot).delete()
        SyncCommand().handle()
        clear_feature_cache()


class ClassEdgeTest(EdgeCase):
    def setUp(self):
        super().setUp()
        self.teacher = self.member("orion")
        self.profile = self.mentor(self.teacher)
        self.lesson = self.a_class("small-gang", self.profile)
        self.asker = self.member("asker")
        self.start = (timezone.now() + timedelta(days=3)).replace(
            second=0, microsecond=0
        )

    def mentor(self, user):
        return MentorProfile.objects.create(
            user=user,
            status=MentorProfile.STATUS_APPROVED,
            weekday_brackets=["USTZ"],
            weekend_brackets=["USTZ"],
            days=list(avail.ALL_DAYS),
        )

    def a_class(self, slug, *mentors, status=MentorClass.STATUS_PUBLISHED):
        found = MentorClass.objects.create(
            slug=slug, title=slug.title(), status=status
        )
        for mentor in mentors:
            MentorClassTeacher.objects.create(
                mentor_class=found,
                mentor=mentor,
                status=MentorClassTeacher.STATUS_ACCEPTED,
            )
        return found

    def request(self, mentor, pilot=None, **fields):
        return MentorRequest.objects.create(
            pilot=pilot or self.pilot,
            mentor=mentor,
            mentor_class=self.lesson,
            weekday_brackets=["USTZ"],
            weekend_brackets=["USTZ"],
            days=list(avail.ALL_DAYS),
            **fields,
        )

    def ask(self, **more):
        return {
            "action": "ask",
            "class": "small-gang",
            "mentor": str(self.profile.pk),
            "timezones": "USTZ",
            "days": "tue",
            **more,
        }

    def test_a_signed_in_non_member_books_and_teaches_nothing(self):
        self.leave_alliance()
        self.blocked("book_a_class", **self.ask())
        self.blocked("teach_a_class", action="apply", note="Me")
        self.assertFalse(MentorRequest.objects.exists())
        self.assertFalse(
            MentorProfile.objects.filter(user=self.pilot).exists()
        )

    def test_missing_unknown_and_too_long_values(self):
        for args in (
            {"action": "ask"},
            {"action": "cancel"},
            {"action": "cancel", "request_id": 999999},
            {"action": "how_it_went", "request_id": 999999, "answer": "bit"},
            self.ask(**{"class": "no-such-class"}),
            self.ask(mentor=""),
            self.ask(mentor="999999"),
            self.ask(note="x" * 1001),
        ):
            with self.subTest(args=str(args)[:80]):
                self.blocked("book_a_class", **args)
        self.assertFalse(MentorRequest.objects.exists())

    def test_a_note_with_a_ping_or_foreign_link_is_not_sent(self):
        for note in (PING, FOREIGN):
            with self.subTest(note=note):
                self.blocked("book_a_class", **self.ask(note=note))
                self.assertFalse(MentorRequest.objects.exists())
        self.told.assert_not_called()

    def test_the_booking_code_works_once(self):
        preview = self.preview("book_a_class", **self.ask())
        self.result("book_a_class", **self.ask(), **self.confirmed(preview))
        MentorRequest.objects.update(status=MentorRequest.STATUS_CANCELLED)
        text = self.late("book_a_class", preview, **self.ask())
        self.assertIn("used already", text)
        self.assertEqual(MentorRequest.objects.count(), 1)

    def test_a_class_hidden_after_the_preview_is_not_booked(self):
        preview = self.preview("book_a_class", **self.ask())
        MentorClass.objects.update(status=MentorClass.STATUS_DRAFT)
        self.late("book_a_class", preview, **self.ask())
        self.assertFalse(MentorRequest.objects.exists())

    def test_a_class_that_has_not_happened_has_no_outcome(self):
        booked = self.request(
            self.profile,
            status=MentorRequest.STATUS_BOOKED,
            starts_at=self.start,
        )
        self.blocked(
            "book_a_class",
            action="how_it_went",
            request_id=booked.pk,
            answer="really",
        )
        booked.refresh_from_db()
        self.assertEqual(booked.pilot_rating or "", "")

    def test_a_mentor_touches_only_their_own_requests(self):
        self.mentor(self.pilot)
        theirs = self.request(self.profile, self.asker)
        booked = self.request(
            self.profile,
            self.member("other"),
            status=MentorRequest.STATUS_BOOKED,
            starts_at=timezone.now() - timedelta(days=1),
        )
        when = {"starts_at": self.start.isoformat()}
        for row, args in (
            (theirs, {"action": "accept", **when}),
            (theirs, {"action": "pass"}),
            (booked, {"action": "move", **when}),
            (booked, {"action": "cancel"}),
            (booked, {"action": "how_it_went", "answer": "no_show"}),
        ):
            before = MentorRequest.objects.values().get(pk=row.pk)
            with self.subTest(args["action"]):
                self.blocked("teach_a_class", request_id=row.pk, **args)
                self.assertEqual(
                    MentorRequest.objects.values().get(pk=row.pk), before
                )

    def test_a_mentor_cannot_use_the_pilots_side_on_an_askers_request(self):
        asked = self.request(self.mentor(self.pilot), self.asker)
        self.blocked("book_a_class", action="cancel", request_id=asked.pk)
        asked.refresh_from_db()
        self.assertNotEqual(asked.status, MentorRequest.STATUS_CANCELLED)

    def test_a_class_is_not_set_in_the_past(self):
        asked = self.request(self.mentor(self.pilot), self.asker)
        self.blocked(
            "teach_a_class",
            action="accept",
            request_id=asked.pk,
            starts_at="2020-01-05 20:00",
        )
        asked.refresh_from_db()
        self.assertIsNone(asked.starts_at)

    def test_a_request_cancelled_after_the_preview_is_not_accepted(self):
        asked = self.request(self.mentor(self.pilot), self.asker)
        args = {
            "action": "accept",
            "request_id": asked.pk,
            "starts_at": self.start.isoformat(),
        }
        preview = self.preview("teach_a_class", **args)
        MentorRequest.objects.update(status=MentorRequest.STATUS_CANCELLED)
        self.late("teach_a_class", preview, **args)
        asked.refresh_from_db()
        self.assertEqual(asked.status, MentorRequest.STATUS_CANCELLED)

    def test_a_removed_mentor_teaches_nothing(self):
        profile = self.mentor(self.pilot)
        profile.status = MentorProfile.STATUS_REMOVED
        profile.save()
        self.blocked(
            "teach_a_class", action="teach", **{"class": "small-gang"}
        )
        self.assertEqual(self.lesson.teachers.count(), 1)

    def test_an_invited_mentor_accepts_a_draft_class(self):
        profile = self.mentor(self.pilot)
        draft = self.a_class("soon", status=MentorClass.STATUS_DRAFT)
        self.blocked("teach_a_class", action="teach", **{"class": "soon"})
        MentorClassTeacher.objects.create(
            mentor_class=draft,
            mentor=profile,
            status=MentorClassTeacher.STATUS_INVITED,
        )
        self.change("teach_a_class", action="teach", **{"class": "soon"})
        self.assertEqual(
            draft.teachers.get().status, MentorClassTeacher.STATUS_ACCEPTED
        )


class ManagerEdgeTest(EdgeCase):
    def setUp(self):
        super().setUp()
        self.guide = Learning.objects.create(
            slug="alpha",
            title="Alpha",
            summary="About alpha",
            url="/guides/alpha/",
            content_kind=ContentKind.values[0],
            estimated_minutes=5,
        )
        self.certificate = Certificate.objects.create(
            slug="tackle", title="Tackle", summary="Hold them down"
        )
        CertificateLearning.objects.create(
            certificate=self.certificate, learning=self.guide
        )

    def state(self):
        return (
            list(Learning.objects.values("title", "summary", "url")),
            list(Certificate.objects.values("title", "summary")),
            list(CertificateLearning.objects.values("learning_id")),
        )

    def test_bad_guide_and_certificate_values_change_nothing(self):
        self.superuser_pilot()
        before = self.state()
        guide = {"action": "edit", "guide": "alpha"}
        cert = {"action": "edit", "certificate": "tackle"}
        for tool, args in (
            ("change_guide", {**guide, "title": ""}),
            ("change_guide", {**guide, "title": "x" * 251}),
            ("change_guide", {**guide, "minutes": 0}),
            ("change_guide", {**guide, "url": "/elsewhere/"}),
            ("change_guide", {**guide, "guide": "nope", "title": "New"}),
            ("change_certificate", {**cert, "guides": "alpha, nope"}),
            ("change_certificate", {**cert, "certificate": "nope"}),
            ("change_certificate", {**cert, "summary": "x" * 2001}),
        ):
            with self.subTest(args=str(args)[:80]):
                self.blocked(tool, **args)
                self.assertEqual(self.state(), before)

    def test_a_ping_or_foreign_link_does_not_get_into_a_guide(self):
        self.superuser_pilot()
        before = self.state()
        for tool, named in (
            ("change_guide", {"guide": "alpha"}),
            ("change_certificate", {"certificate": "tackle"}),
        ):
            for text in (PING, FOREIGN):
                with self.subTest(tool=tool, text=text):
                    self.blocked(tool, action="edit", summary=text, **named)
                    self.assertEqual(self.state(), before)

    def test_a_guide_changed_by_someone_else_after_the_preview(self):
        self.superuser_pilot()
        args = {"action": "edit", "guide": "alpha", "title": "Mine"}
        preview = self.preview("change_guide", **args)
        Learning.objects.update(title="Theirs")
        self.late("change_guide", preview, **args)
        self.assertEqual(Learning.objects.get(slug="alpha").title, "Theirs")

    def test_a_right_lost_after_the_preview_stops_the_save(self):
        self.superuser_pilot()
        args = {"action": "edit", "guide": "alpha", "title": "Mine"}
        preview = self.preview("change_guide", **args)
        self.pilot.is_superuser = False
        self.pilot.save()
        clear_feature_cache()
        self.late("change_guide", preview, **args)
        self.assertEqual(Learning.objects.get(slug="alpha").title, "Alpha")

    def test_a_tag_code_does_not_fit_another_tag_or_a_deleted_one(self):
        self.superuser_pilot()
        first = EveTag.objects.create(tag="First")
        EveTag.objects.create(tag="Second")
        args = {"action": "rename", "tag": "First", "name": "Renamed"}
        preview = self.preview("change_post_tag", **args)
        self.late("change_post_tag", preview, **{**args, "tag": "Second"})
        first.delete()
        self.late("change_post_tag", preview, **args)
        self.assertEqual([t.tag for t in EveTag.objects.all()], ["Second"])

    def test_bad_tag_creator_and_topic_values(self):
        self.superuser_pilot()
        EveTag.objects.create(tag="First")
        EveTag.objects.create(tag="Second")
        HelpRequestCategory.objects.create(title="Freight", code="f")
        rename = {"action": "rename", "tag": "First"}
        topic = {"action": "edit", "topic": "Freight"}
        for tool, args in (
            ("change_post_tag", {"action": "add", "name": "   "}),
            ("change_post_tag", {"action": "add", "name": "x" * 101}),
            ("change_post_tag", {"action": "add", "name": "@everyone"}),
            ("change_post_tag", {**rename, "name": "second"}),
            ("change_creator_item", {"action": "hide", "item_id": 999999}),
            ("change_help_category", {**topic, "title": ""}),
            ("change_help_category", {**topic, "title": "x" * 101}),
            ("change_help_category", {**topic, "description": PING}),
            ("change_help_category", {**topic, "topic": "Nope"}),
        ):
            with self.subTest(tool=tool, args=str(args)[:80]):
                self.blocked(tool, **args)
        self.assertEqual(
            sorted(t.tag for t in EveTag.objects.all()), ["First", "Second"]
        )
        row = HelpRequestCategory.objects.get()
        self.assertEqual((row.title, row.description), ("Freight", ""))

    def test_a_plain_member_changes_no_site_content(self):
        EveTag.objects.create(tag="First")
        HelpRequestCategory.objects.create(title="Freight", code="f")
        account = CreatorAccount.objects.create(
            user=self.member("maker"), provider="youtube", platform_user_id="1"
        )
        item = CreatorItem.objects.create(
            account=account,
            provider="youtube",
            external_id="v",
            kind="video",
            title="Roam",
        )
        before = self.state()
        for tool, args in (
            ("change_guide", {"action": "edit", "guide": "alpha"}),
            (
                "change_certificate",
                {"action": "edit", "certificate": "tackle"},
            ),
            ("change_post_tag", {"action": "add", "name": "New"}),
            ("change_creator_item", {"action": "hide", "item_id": item.pk}),
            (
                "change_help_category",
                {"action": "turn_off", "topic": "Freight"},
            ),
        ):
            with self.subTest(tool=tool):
                if tool == "change_guide":
                    args["title"] = "Mine"
                if tool == "change_certificate":
                    args["title"] = "Mine"
                self.blocked(tool, **args)
        self.assertEqual(self.state(), before)
        self.assertEqual(EveTag.objects.count(), 1)
        item.refresh_from_db()
        self.assertFalse(item.hidden)
        self.assertTrue(HelpRequestCategory.objects.get().is_active)

    def test_an_area_switched_off_after_the_preview(self):
        self.superuser_pilot()
        args = {"action": "edit", "guide": "alpha", "title": "Mine"}
        preview = self.preview("change_guide", **args)
        AgentAreaSwitch.objects.filter(area=AgentArea.LEARNING).update(
            changes=False
        )
        self.late("change_guide", preview, **args)
        self.assertEqual(Learning.objects.get(slug="alpha").title, "Alpha")

    def test_payout_codes_never_appear(self):
        self.superuser_pilot()
        FwPayoutEventCode.objects.update_or_create(
            event_code=987654, defaults={"label": "Zzsecretpayout"}
        )
        for tool, args in (
            ("find_settings", {"search": "Zzsecretpayout"}),
            ("find_settings", {"search": "987654"}),
            ("find_settings", {"search": "payout"}),
            ("find_settings", {"search": "", "contains": "Zzsecret"}),
            ("get_settings", {}),
            ("get_settings", {"section": "payout_codes"}),
        ):
            with self.subTest(args=args):
                text = str(self.reply(tool, args))
                # The search echoes what was asked; rows must not carry it.
                data = self.reply(tool, args).get("result", {})
                rows = data.get("structuredContent", {}).get("data", [])
                self.assertNotIn("Zzsecretpayout", str(rows))
                self.assertNotIn("987654", str(rows))
                self.assertNotIn("Payout codes", text)


class ProjectAndPostEdgeTest(EdgeCase):
    def test_unknown_deleted_and_unnamed_projects(self):
        self.corporation(98000001, ceo=self.pilot)
        project = Project.objects.create(name="Gone", lead=self.pilot)
        args = {"action": "finish", "project_id": project.pk}
        preview = self.preview("run_project", **args)
        project.delete()
        self.late("run_project", preview, **args)
        for bad in (
            args,
            {"action": "finish"},
            {"action": "start"},
            {"action": "start", "name": "   "},
            {"action": "start", "name": "x" * 121},
            {"action": "start", "name": "Ok", "target_date": "2027-02-30"},
            {"action": "start", "name": "Ok", "link": "javascript:alert(1)"},
            {"action": "start", "name": PING},
        ):
            with self.subTest(args=str(bad)[:80]):
                self.blocked("run_project", **bad)
        self.assertFalse(Project.objects.exists())

    def test_a_project_finished_after_the_preview(self):
        self.corporation(98000001, ceo=self.pilot)
        project = Project.objects.create(name="Move", lead=self.pilot)
        args = {
            "action": "update",
            "project_id": project.pk,
            "health": "on_track",
            "details": "Fine",
        }
        preview = self.preview("run_project", **args)
        Project.objects.update(status=Project.STATUS_FINISHED)
        self.late("run_project", preview, **args)
        self.assertFalse(project.updates.exists())
        self.blocked("run_project", action="finish", project_id=project.pk)

    def test_a_lead_changed_after_the_preview(self):
        self.corporation(98000001, ceo=self.pilot)
        project = Project.objects.create(name="Move", lead=self.pilot)
        args = {"action": "finish", "project_id": project.pk}
        preview = self.preview("run_project", **args)
        project.lead = self.member("heir")
        project.save()
        self.late("run_project", preview, **args)
        project.refresh_from_db()
        self.assertEqual(project.status, Project.STATUS_OPEN)

    def post(self, **fields):
        values = {
            "title": "Old",
            "slug": "old",
            "seo_description": "s",
            "content": "c",
            "user": self.pilot,
            **fields,
        }
        return EvePost.objects.create(**values)

    def test_editing_a_trashed_post_does_not_bring_it_back(self):
        post = self.post(state="trash")
        args = {"action": "edit", "post_id": post.pk, "content": "d"}
        _, result = self.result("write_site_post", **args)
        if not result["isError"]:
            preview = result["structuredContent"]
            self.result("write_site_post", **args, **self.confirmed(preview))
        post.refresh_from_db()
        self.assertEqual(post.state, "trash")

    def test_bad_post_values_change_nothing(self):
        post = self.post()
        edit = {"action": "edit", "post_id": post.pk}
        draft = {
            "action": "draft",
            "title": "New",
            "summary": "s",
            "content": "c",
        }
        for args in (
            {"action": "edit", "content": "d"},
            {**edit, "post_id": 999999, "content": "d"},
            edit,
            {**edit, "title": "x" * 251},
            {**edit, "content": "x" * 20001},
            {**edit, "content": PING},
            {**draft, "title": "Old"},
            {**draft, "state": "published"},
            {k: v for k, v in draft.items() if k != "title"},
        ):
            with self.subTest(args=str(args)[:80]):
                self.blocked("write_site_post", **args)
        self.assertEqual(
            list(EvePost.objects.values_list("title", "content", "state")),
            [("Old", "c", "draft")],
        )

    def test_a_post_that_changed_hands_after_the_preview(self):
        post = self.post()
        args = {"action": "edit", "post_id": post.pk, "content": "d"}
        preview = self.preview("write_site_post", **args)
        post.user = self.member("other")
        post.save()
        self.late("write_site_post", preview, **args)
        post.refresh_from_db()
        self.assertEqual(post.content, "c")


class TicketEdgeTest(EdgeCase):
    def setUp(self):
        super().setUp()
        self.topic = HelpRequestCategory.objects.create(
            title="Freight", code="supply.freighters", description="Hello"
        )
        helper = self.member("helper")
        DiscordUser.objects.create(id=222, user=helper, discord_tag="h")
        DiscordUser.objects.create(id=111, user=self.pilot, discord_tag="p")
        self.topic.assignees.add(helper)
        HelpTicketPanel.objects.update_or_create(
            pk=1, defaults={"channel_id": 777}
        )
        patch = mock.patch.object(help_ticket_tools, "discord_api")
        self.discord = patch.start()
        self.addCleanup(patch.stop)
        self.discord.create_thread.return_value = {"id": "888"}

    def open(self, details="Stuck contract", **more):
        return {
            "action": "open",
            "topic": "Freight",
            "details": details,
            **more,
        }

    def test_empty_long_and_pinging_tickets_reach_nobody(self):
        for details in ("", "   ", "x" * 4001, PING, "@here help"):
            with self.subTest(details=details[:40]):
                self.blocked("open_help_ticket", **self.open(details))
        self.blocked("open_help_ticket", action="open", topic="Freight")
        self.assertFalse(HelpTicket.objects.exists())
        self.discord.create_thread.assert_not_called()

    def test_two_previews_still_make_one_ticket_a_minute(self):
        one = self.preview("open_help_ticket", **self.open("First problem"))
        two = self.preview("open_help_ticket", **self.open("Second problem"))
        self.result(
            "open_help_ticket",
            **self.open("First problem"),
            **self.confirmed(one),
        )
        self.late("open_help_ticket", two, **self.open("Second problem"))
        self.assertEqual(HelpTicket.objects.count(), 1)
        self.discord.create_thread.assert_called_once()

    def test_a_topic_switched_off_after_the_preview(self):
        preview = self.preview("open_help_ticket", **self.open())
        HelpRequestCategory.objects.update(is_active=False)
        self.late("open_help_ticket", preview, **self.open())
        self.assertFalse(HelpTicket.objects.exists())
        self.discord.create_thread.assert_not_called()

    def test_a_ticket_already_closed_is_not_closed_again(self):
        self.change("open_help_ticket", **self.open())
        ticket = HelpTicket.objects.get()
        args = {"action": "close", "ticket_id": ticket.pk}
        preview = self.preview("open_help_ticket", **args)
        self.result("open_help_ticket", **args, **self.confirmed(preview))
        self.late("open_help_ticket", preview, **args)
        self.blocked("open_help_ticket", **args)
        self.blocked("open_help_ticket", action="close", ticket_id=999999)
        self.discord.close_thread.assert_called_once()

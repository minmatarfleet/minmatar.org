"""Classes, mentors, guides and certificates (#3850, step 6)."""

from datetime import timedelta
from unittest import mock

from django.core.exceptions import ValidationError
from django.utils import timezone

from agent_access import learning_tools
from agent_access.models import AgentChange
from agent_access.site_calls import SiteRefused
from agent_access.tests.test_change_tools import ChangeCase
from audit.models import AuditEntry
from eveonline.models import EvePlayer
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from learning.guide_lists import guide_slugs, set_guides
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
    UserCertificateAward,
)
from manage_hub.changes import UndoRefused, undo


class LearningCase(ChangeCase):
    def setUp(self):
        super().setUp()
        # Again, now that the pilots' own alliance is there.
        SyncCommand().handle()
        clear_feature_cache()
        patch = mock.patch("learning.mentors.service._dm")
        self.told = patch.start()
        self.addCleanup(patch.stop)

    def mentor(self, user, name="Orion"):
        return MentorProfile.objects.create(
            user=user,
            status=MentorProfile.STATUS_APPROVED,
            weekday_brackets=["USTZ"],
            weekend_brackets=["USTZ"],
            days=list(avail.ALL_DAYS),
        )

    def a_class(self, slug, *mentors, **fields):
        found = MentorClass.objects.create(
            slug=slug,
            title=slug.replace("-", " ").title(),
            status=fields.pop("status", MentorClass.STATUS_PUBLISHED),
            **fields,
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
            mentor_class=fields.pop("mentor_class", None)
            or self.a_class("wormholes", mentor),
            weekday_brackets=["USTZ"],
            weekend_brackets=["USTZ"],
            days=list(avail.ALL_DAYS),
            **fields,
        )

    def applied(self, name, user, /, **args):
        """An action that waits for approval, run as the one who approves."""
        tool = next(t for t in learning_tools.LEARNING_TOOLS if t.name == name)
        plan = tool.plan(user, args)
        self.assertNotEqual(plan.before, plan.after)
        self.assertEqual(plan.now(), plan.before)
        plan.save()
        self.assertEqual(plan.now(), plan.after)
        return plan

    def make_superuser(self):
        self.pilot.is_superuser = True
        self.pilot.save()


class BookAClassTest(LearningCase):
    def setUp(self):
        super().setUp()
        self.teacher = self.member("orion")
        self.profile = self.mentor(self.teacher)
        self.lesson = self.a_class("small-gang", self.profile)

    def ask(self, **more):
        return {
            "action": "ask",
            "class": "small-gang",
            "mentor": str(self.profile.pk),
            "timezones": "ustz",
            "days": "tue, Thursday",
            **more,
        }

    def test_the_pilot_asks_and_cancels(self):
        self.change("book_a_class", **self.ask(note="I fly a Rifter"))
        asked = MentorRequest.objects.get()
        self.assertEqual(asked.pilot, self.pilot)
        self.assertEqual(asked.mentor, self.profile)
        self.assertEqual(asked.note, "I fly a Rifter")
        self.assertEqual(asked.weekend_brackets, ["USTZ"])
        self.assertEqual(asked.days, [1, 3])

        text = self.refused("the site said no", "book_a_class", **self.ask())
        self.assertIn("already have this class", text)

        data = self.change(
            "book_a_class", action="cancel", request_id=asked.pk
        )
        self.assertEqual(data["now"], "cancelled")

    def test_the_sites_rules_hold(self):
        self.lesson.requirements = [{"kind": "accounts", "value": "3"}]
        self.lesson.save()
        text = self.refused("the site said no", "book_a_class", **self.ask())
        self.assertIn("You don't meet", text)
        self.assertFalse(MentorRequest.objects.exists())

    def test_what_does_not_fit_is_refused(self):
        self.refused(
            "a value that fits", "book_a_class", **self.ask(timezones="Mars")
        )
        self.refused(
            "a value that fits", "book_a_class", **self.ask(days="noday")
        )
        self.refused(
            "one clear target", "book_a_class", **self.ask(mentor="Nobody")
        )

    def test_a_draft_class_is_not_found(self):
        self.a_class("secret", self.profile, status=MentorClass.STATUS_DRAFT)
        self.refused(
            "the site said no",
            "book_a_class",
            **{**self.ask(), "class": "secret"},
        )

    def test_someone_elses_request_is_not_found(self):
        theirs = self.request(self.profile, self.member("stranger"))
        for tool in ("book_a_class", "teach_a_class"):
            with self.subTest(tool=tool):
                self.refused(
                    "the site said no",
                    tool,
                    action="cancel",
                    request_id=theirs.pk,
                )

    def test_how_it_went_is_kept_once(self):
        done = self.request(
            self.profile,
            status=MentorRequest.STATUS_BOOKED,
            starts_at=timezone.now() - timedelta(days=1),
        )
        args = {
            "action": "how_it_went",
            "request_id": done.pk,
            "answer": "really",
        }
        self.refused(
            "a value that fits",
            "book_a_class",
            **{**args, "answer": "no_show"},
        )
        self.change("book_a_class", **args, note="Learned a lot")
        done.refresh_from_db()
        self.assertEqual(done.pilot_note, "Learned a lot")
        self.assertEqual(done.pilot_rating, "really")


class TeachAClassTest(LearningCase):
    def setUp(self):
        super().setUp()
        self.asker = self.member("asker")
        self.start = (timezone.now() + timedelta(days=3)).replace(
            second=0, microsecond=0
        )

    def test_a_pilot_asks_to_mentor(self):
        self.change("teach_a_class", action="apply", note="I run roams")
        profile = MentorProfile.objects.get(user=self.pilot)
        self.assertEqual(profile.status, MentorProfile.STATUS_APPLIED)

    def test_a_pilot_who_is_not_a_mentor_teaches_nothing(self):
        self.a_class("small-gang")
        args = {"action": "teach", "class": "small-gang"}
        preview = self.preview("teach_a_class", **args)
        self.refused(
            "the site said no",
            "teach_a_class",
            **args,
            **self.confirmed(preview),
        )
        self.assertFalse(MentorClassTeacher.objects.exists())

    def test_a_mentor_takes_moves_and_drops_a_class(self):
        asked = self.request(self.mentor(self.pilot), self.asker)
        when = {"request_id": asked.pk, "starts_at": self.start.isoformat()}
        self.change("teach_a_class", action="accept", bring="A Rifter", **when)
        asked.refresh_from_db()
        self.assertEqual(asked.starts_at, self.start)

        later = self.start + timedelta(hours=1)
        data = self.change(
            "teach_a_class",
            action="move",
            request_id=asked.pk,
            starts_at=f"{later:%Y-%m-%d %H:%M}",
        )
        # A pilot's words are never part of a state (they could give orders).
        self.assertIn("bring list", data["now"])
        self.assertNotIn("Rifter", data["now"])
        asked.refresh_from_db()
        self.assertEqual(asked.starts_at, later)

        self.change("teach_a_class", action="cancel", request_id=asked.pk)

    def test_a_request_is_passed_on(self):
        asked = self.request(self.mentor(self.pilot), self.asker)
        self.change("teach_a_class", action="pass", request_id=asked.pk)

    def test_a_missing_time_lists_what_suits_both(self):
        asked = self.request(self.mentor(self.pilot), self.asker)
        text = self.refused(
            "a value that fits",
            "teach_a_class",
            action="accept",
            request_id=asked.pk,
        )
        self.assertIn("Both pilots play at", text)
        self.refused(
            "a value that fits",
            "teach_a_class",
            action="accept",
            request_id=asked.pk,
            starts_at="tomorrow",
        )

    def test_a_mentor_says_how_each_class_went(self):
        profile = self.mentor(self.pilot)
        lesson = self.a_class("roams", profile)
        for outcome in ("done", "another", "no_show", "moved"):
            with self.subTest(outcome=outcome):
                booked = self.request(
                    profile,
                    self.asker,
                    mentor_class=lesson,
                    status=MentorRequest.STATUS_BOOKED,
                    starts_at=timezone.now() - timedelta(days=1),
                )
                preview = self.preview(
                    "teach_a_class",
                    action="how_it_went",
                    request_id=booked.pk,
                    answer=outcome,
                )
                _, result = self.result(
                    "teach_a_class",
                    action="how_it_went",
                    request_id=booked.pk,
                    answer=outcome,
                    **self.confirmed(preview),
                )
                self.assertFalse(result["isError"], result)
                MentorRequest.objects.all().delete()

    def test_a_mentor_starts_and_stops_teaching(self):
        self.mentor(self.pilot)
        lesson = self.a_class("small-gang")
        args = {"class": lesson.slug}
        self.change("teach_a_class", action="teach", **args)
        self.assertTrue(lesson.teachers.exists())
        self.change("teach_a_class", action="stop_teaching", **args)
        self.assertFalse(lesson.teachers.exists())


class ManagersTest(LearningCase):
    def setUp(self):
        super().setUp()
        self.make_superuser()
        self.guides = [
            Learning.objects.create(
                slug=slug,
                title=slug.title(),
                url=f"/guides/{slug}/",
                content_kind=ContentKind.values[0],
                estimated_minutes=5,
            )
            for slug in ("alpha", "bravo", "charlie")
        ]
        self.certificate = Certificate.objects.create(
            slug="tackle", title="Tackle", summary="Hold them down"
        )
        CertificateLearning.objects.create(
            certificate=self.certificate, learning=self.guides[0]
        )

    def test_a_guide_changes_only_what_was_asked_and_can_be_undone(self):
        self.change(
            "change_guide",
            action="edit",
            guide="alpha",
            title="First steps",
            minutes=9,
        )
        guide = self.guides[0]
        guide.refresh_from_db()
        self.assertEqual(
            (guide.title, guide.estimated_minutes, guide.url),
            ("First steps", 9, "/guides/alpha/"),
        )
        entry = AuditEntry.objects.get(target_type="learning.Learning")
        self.assertEqual(entry.user, self.pilot)
        undo(self.pilot, entry.pk)
        guide.refresh_from_db()
        self.assertEqual((guide.title, guide.estimated_minutes), ("Alpha", 5))

    def test_a_change_deep_in_a_long_text_shows(self):
        guide = self.guides[0]
        guide.summary = "word " * 200
        guide.save()
        self.change(
            "change_guide",
            action="edit",
            guide="alpha",
            summary="word " * 150 + "WORD " + "word " * 48 + "word",
        )
        guide.refresh_from_db()
        self.assertIn("WORD", guide.summary)

    def test_a_mentor_classs_guide_is_edited_with_the_class(self):
        Learning.objects.filter(slug="alpha").update(
            content_kind=ContentKind.MENTOR_CLASS
        )
        args = {"action": "edit", "guide": "alpha", "title": "Other"}
        preview = self.preview("change_guide", **args)
        self.refused(
            "the site said no",
            "change_guide",
            **args,
            **self.confirmed(preview),
        )

    def test_a_certificates_guides_change_and_go_back(self):
        self.change(
            "change_certificate",
            action="edit",
            certificate="Tackle",
            guides="charlie, alpha",
        )

        def slugs():
            return [
                link.learning.slug
                for link in self.certificate.certificate_learnings.all()
            ]

        self.assertEqual(slugs(), ["charlie", "alpha"])
        self.certificate.refresh_from_db()
        self.assertEqual(self.certificate.summary, "Hold them down")
        undo(self.pilot, AuditEntry.objects.get().pk)
        self.assertEqual(slugs(), ["alpha"])

    def test_nothing_named_to_change_is_refused(self):
        self.refused(
            "a value that fits", "change_guide", action="edit", guide="alpha"
        )

    def test_undo_never_leaves_a_certificate_without_its_guides(self):
        self.certificate.published = True
        self.certificate.save()
        link = self.certificate.certificate_learnings.get()
        slug = link.learning.slug
        link.delete()
        self.change(
            "change_certificate",
            action="edit",
            certificate="Tackle",
            guides=slug,
        )
        with self.assertRaises(UndoRefused):
            undo(self.pilot, AuditEntry.objects.latest("pk").pk)
        self.assertEqual(guide_slugs(self.certificate), [slug])
        with self.assertRaises(ValidationError):
            set_guides(self.certificate, [slug, "renamed-since"])
        self.assertEqual(guide_slugs(self.certificate), [slug])

    def test_a_certificate_is_given_and_taken_back(self):
        pilot = self.member("student")
        self.character(pilot, 9100, 98000001)
        name = pilot.evecharacter_set.get().character_name
        args = {"certificate": "Tackle", "pilot": name, "note": "On a roam"}
        self.applied(
            "change_certificate_award", self.pilot, action="give", **args
        )
        self.assertTrue(UserCertificateAward.objects.filter(user=pilot))
        self.applied(
            "change_certificate_award", self.pilot, action="take_back", **args
        )
        self.assertFalse(UserCertificateAward.objects.exists())

    def test_a_class_is_written_edited_published_and_hidden(self):
        self.applied(
            "change_class",
            self.pilot,
            action="create",
            title="Wormhole basics",
            minutes=45,
            requirements="accounts: 2",
        )
        lesson = MentorClass.objects.get()
        self.assertEqual(lesson.status, MentorClass.STATUS_DRAFT)
        self.assertEqual(
            lesson.requirements, [{"kind": "accounts", "value": "2"}]
        )
        named = {"class": lesson.slug}
        self.applied(
            "change_class", self.pilot, action="edit", summary="Scan", **named
        )
        lesson.refresh_from_db()
        self.assertEqual((lesson.summary, lesson.minutes), ("Scan", 45))
        self.assertEqual(len(lesson.requirements), 1)
        for verb in ("publish", "hide"):
            self.applied("change_class", self.pilot, action=verb, **named)

    def test_mentors_are_decided_on(self):
        applicant = self.member("applicant")
        self.main_of(applicant, 9200, "Applicant")
        profile = MentorProfile.objects.create(user=applicant)
        for verb in ("approve", "remove"):
            self.applied(
                "decide_mentor", self.pilot, action=verb, pilot="Applicant"
            )
        profile.refresh_from_db()
        self.assertEqual(profile.status, MentorProfile.STATUS_REMOVED)

        self.main_of(self.member("quiet"), 9201, "Quiet Pilot")
        self.applied(
            "decide_mentor", self.pilot, action="approve", pilot="quiet pilot"
        )

    def main_of(self, user, character_id, name):
        character = self.character(user, character_id, 98000001)
        character.character_name = name
        character.save()
        EvePlayer.objects.update_or_create(
            user=user,
            defaults={"nickname": name, "primary_character": character},
        )

    def test_whoever_may_not_manage_learning_changes_nothing(self):
        plain = self.member("plain")
        for name, args in (
            ("change_guide", {"action": "edit", "guide": "alpha"}),
            (
                "change_certificate",
                {"action": "edit", "certificate": "tackle"},
            ),
            ("change_class", {"action": "create", "title": "x"}),
            ("decide_mentor", {"action": "approve", "pilot": "x"}),
            (
                "change_certificate_award",
                {
                    "action": "give",
                    "certificate": "tackle",
                    "pilot": "x",
                    "note": "x",
                },
            ),
        ):
            tool = next(
                t for t in learning_tools.LEARNING_TOOLS if t.name == name
            )
            with self.subTest(tool=name), self.assertRaises(SiteRefused):
                tool.plan(plain, args)
        self.assertFalse(AgentChange.objects.exists())

"""Posts, tags, creators, help topics, automatic tasks, surveys and reading
settings (#3850, step 6)."""

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import Group
from django.utils import timezone

from agent_access import content_tools, pilot, settings_read
from agent_access.models import AgentArea, AgentAreaSwitch
from agent_access.site_calls import SiteRefused
from agent_access.tests.test_change_tools import ChangeCase
from audit.models import AuditEntry
from campaigns.models import Campaign
from creators.models import CreatorAccount, CreatorItem
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from help_tickets.models import HelpRequestCategory
from manage_hub.assistant_actions import ACTIONS
from manage_hub.changes import undo
from manage_hub.models import AssistantRequest
from manage_hub.screens import SCREENS
from posts.models import EvePost, EveTag
from surveys.models import SurveyCampaign
from taskboard.models import TaskRuleSetting


def tool(name):
    return next(t for t in content_tools.CONTENT_TOOLS if t.name == name)


class ContentCase(ChangeCase):
    def setUp(self):
        super().setUp()
        SyncCommand().handle()
        clear_feature_cache()

    def make_superuser(self):
        self.pilot.is_superuser = True
        self.pilot.save()

    def applied(self, name, user, /, **args):
        plan = tool(name).plan(user, args)
        self.assertNotEqual(plan.before, plan.after)
        self.assertEqual(plan.now(), plan.before)
        plan.save()
        self.assertEqual(plan.now(), plan.after)
        return plan


class SitePostTest(ContentCase):
    def draft(self, **more):
        return {
            "action": "draft",
            "title": "How we took the gate",
            "summary": "A short story",
            "content": "It was dark.",
            **more,
        }

    def test_a_draft_is_kept_and_never_published(self):
        tag = EveTag.objects.create(tag="Combat")
        self.change("write_site_post", **self.draft(tags="combat"))
        post = EvePost.objects.get()
        self.assertEqual((post.state, post.user), ("draft", self.pilot))
        self.assertEqual(list(post.tags.all()), [tag])

        self.change(
            "write_site_post",
            action="edit",
            post_id=post.pk,
            content="It was very dark.",
        )
        post.refresh_from_db()
        self.assertEqual(
            (post.state, post.content, post.title),
            ("draft", "It was very dark.", "How we took the gate"),
        )
        self.assertEqual(list(post.tags.all()), [tag])

    def test_an_edit_leaves_a_published_post_published(self):
        post = EvePost.objects.create(
            title="Old",
            slug="old",
            state="published",
            seo_description="s",
            content="c",
            user=self.pilot,
        )
        preview = self.preview(
            "write_site_post", action="edit", post_id=post.pk, content="d"
        )
        self.assertIn("at once", preview["status"])
        self.change(
            "write_site_post", action="edit", post_id=post.pk, content="d"
        )
        post.refresh_from_db()
        self.assertEqual((post.state, post.content), ("published", "d"))

    def test_a_post_published_after_the_preview_is_not_edited(self):
        post = EvePost.objects.create(
            title="Mine", slug="mine", content="old", user=self.pilot
        )
        args = {"action": "edit", "post_id": post.pk, "content": "new"}
        preview = self.preview("write_site_post", **args)
        EvePost.objects.filter(pk=post.pk).update(state="published")
        self.refused(
            "know the current value",
            "write_site_post",
            **args,
            **self.confirmed(preview),
        )
        post.refresh_from_db()
        self.assertEqual(post.content, "old")

    def test_a_title_that_is_taken_is_refused(self):
        EvePost.objects.create(
            title="Taken", slug="taken", user=self.member("writer")
        )
        self.refused(
            "the site said no", "write_site_post", **self.draft(title="taken")
        )

    def test_someone_elses_post_and_an_empty_text_are_refused(self):
        theirs = EvePost.objects.create(
            title="Theirs",
            slug="t",
            seo_description="s",
            content="c",
            user=self.member("author"),
        )
        self.make_superuser()
        text = self.refused(
            "the site said no",
            "write_site_post",
            action="edit",
            post_id=theirs.pk,
            content="Mine now",
        )
        self.assertNotIn("Theirs", text)
        self.refused(
            "a value that fits", "write_site_post", **self.draft(content=" ")
        )
        self.refused(
            "one clear target", "write_site_post", **self.draft(tags="Nope")
        )
        self.refused(
            "one clear target", "write_site_post", **self.draft(group="Nope")
        )
        self.refused(
            "clean text",
            "write_site_post",
            **self.draft(content="See https://example.com/x"),
        )


class SettingsChangeTest(ContentCase):
    def setUp(self):
        super().setUp()
        self.make_superuser()

    def test_a_tag_is_added_and_renamed(self):
        self.change("change_post_tag", action="add", name="Industry")
        self.refused(
            "nothing to change",
            "change_post_tag",
            action="add",
            name="industry",
        )
        self.change(
            "change_post_tag", action="rename", tag="industry", name="Building"
        )
        self.assertEqual(EveTag.objects.get().tag, "Building")

    def test_a_creators_item_is_featured_and_hidden(self):
        account = CreatorAccount.objects.create(
            user=self.pilot,
            provider="youtube",
            platform_user_id="1",
        )
        item = CreatorItem.objects.create(
            account=account,
            provider="youtube",
            external_id="v",
            kind="video",
            title="Roam",
        )
        for action in ("feature", "hide", "show", "stop_featuring"):
            self.change("change_creator_item", action=action, item_id=item.pk)
        self.refused(
            "nothing to change",
            "change_creator_item",
            action="show",
            item_id=item.pk,
        )
        entry = AuditEntry.objects.filter(
            target_type="creators.CreatorItem"
        ).latest("pk")
        undo(self.pilot, entry.pk)
        item.refresh_from_db()
        self.assertTrue(item.featured)

    def test_a_help_topic_changes(self):
        topic = HelpRequestCategory.objects.create(title="Freight", code="f")
        self.change(
            "change_help_category",
            action="edit",
            topic="Freight",
            description="Hauling and contracts",
        )
        self.change("change_help_category", action="turn_off", topic="Freight")
        topic.refresh_from_db()
        self.assertEqual(
            (topic.title, topic.description, topic.is_active),
            ("Freight", "Hauling and contracts", False),
        )

    def test_an_automatic_task_waits_for_approval(self):
        args = {
            "action": "change",
            "rule": "reauth_character",
            "field": "stop_after_days",
            "value": "30",
        }
        preview = self.preview("change_task_rule", **args)
        data, result = self.result(
            "change_task_rule", **args, **self.confirmed(preview)
        )
        self.assertFalse(result["isError"], result)
        self.assertTrue(data["drafted"])
        self.assertFalse(AssistantRequest.objects.exists())
        rule = TaskRuleSetting.objects.get(rule="reauth_character")
        self.assertIsNone(rule.stop_after_days)
        self.refused(
            "the site said no", "change_task_rule", **{**args, "value": "900"}
        )
        self.refused(
            "a value that fits",
            "change_task_rule",
            **{**args, "field": "enabled", "value": "maybe"},
        )


class SurveyTest(ContentCase):
    def test_a_survey_from_start_to_close(self):
        self.make_superuser()
        survey = "change_survey"
        self.applied(survey, self.pilot, action="start", year=2027, quarter=2)
        found = SurveyCampaign.objects.get(year=2027)
        named = {"survey_id": found.pk}
        found.spotlight_questions = [
            {
                "key": "old_key",
                "type": "agree",
                "label": "Is it fun?",
                "help": "On a good day",
                "choices": [],
                "required": False,
            }
        ]
        found.save()
        self.applied(
            survey,
            self.pilot,
            action="edit",
            title="Spring",
            closes_at="2027-07-01 12:00",
            questions="agree | Is it fun? | | required\n"
            "single | Where do you live? | Highsec; Yes, Lowsec",
            **named,
        )
        found.refresh_from_db()
        rows = found.spotlight_questions
        self.assertEqual(
            [(r["key"], r["required"], r["choices"], r["help"]) for r in rows],
            [
                ("old_key", True, [], "On a good day"),
                ("where_do_you_live", False, ["Highsec", "Yes, Lowsec"], ""),
            ],
        )
        self.assertEqual(found.closes_at.hour, 12)
        plan = tool(survey).plan(
            self.pilot,
            {
                "action": "edit",
                "questions": "agree | Is it any fun? | | required | | old_key",
                **named,
            },
        )
        self.assertIn("Taken off, with their answers: Where", plan.after)
        plan.save()
        self.assertEqual(plan.now(), plan.after)
        found.refresh_from_db()
        [row] = found.spotlight_questions
        self.assertEqual(
            (row["key"], row["label"]), ("old_key", "Is it any fun?")
        )
        self.applied(survey, self.pilot, action="open", **named)
        self.applied(survey, self.pilot, action="close", **named)

        with self.assertRaises(Exception) as caught:
            tool(survey).plan(
                self.pilot,
                {"action": "edit", "questions": "What do you like?", **named},
            )
        self.assertIn("a value that fits", str(caught.exception))

    def test_other_pilots_get_nothing(self):
        for args in (
            {"action": "start", "year": 2027, "quarter": 2},
            {"action": "open", "survey_id": 1},
        ):
            with self.assertRaises(SiteRefused):
                tool("change_survey").plan(self.pilot, args)


class ReconnectTest(ContentCase):
    def row(self, user_id, name, **more):
        return {
            "user_id": user_id,
            "username": name,
            "main_character_name": name,
            "characters": [name],
            "on_leave": False,
            "discord_linked": True,
            "last_messaged": None,
            "next_message_at": None,
            **more,
        }

    def test_only_pilots_the_list_has_and_can_reach(self):
        rows = [
            self.row(1, "One"),
            self.row(2, "Two", on_leave=True),
            self.row(3, "Three", discord_linked=False),
            self.row(
                5,
                "Five",
                next_message_at=timezone.now() + timedelta(days=1),
            ),
        ]
        plan = tool("message_pilots_to_reconnect").plan
        calls = []

        def call(user, function, **values):
            calls.append((function, values))
            if function is content_tools.get_pilots:
                return [dict(row) for row in rows]
            rows[0]["last_messaged"] = "now"
            return {}

        with mock.patch.object(content_tools.site_calls, "call", call):
            made = plan(self.pilot, {"action": "send", "pilots": "one, 1"})
            self.assertEqual(made.before, "last messaged: One never")
            made.save()
            self.assertEqual(calls[-1][1]["payload"].user_ids, [1])
            self.assertEqual(made.now(), made.after)
            for name in ("Two", "Three", "Four", "Five", " "):
                with self.subTest(name=name), self.assertRaises(Exception):
                    plan(self.pilot, {"action": "send", "pilots": name})

    def test_a_pilot_without_the_right_sees_no_list(self):
        with self.assertRaises(SiteRefused):
            tool("message_pilots_to_reconnect").plan(
                self.pilot, {"action": "send", "pilots": "One"}
            )


class ReadSettingsTest(ContentCase):
    def test_every_screen_has_an_area(self):
        self.assertEqual(
            {screen.key for screen in SCREENS},
            set(settings_read.SCREEN_AREAS),
        )
        for name, (screen, _) in settings_read.SECTIONS.items():
            self.assertIn(screen, settings_read.SCREEN_AREAS, name)
            self.assertNotIn(screen, settings_read.SITE_ONLY)

    def test_every_section_answers_a_superuser(self):
        self.make_superuser()
        # What a section still asks for: an argument, or the site's own step.
        needs = {
            "class": "class_id",
            "creator_items": "account_id",
            "srp_amounts": "srp_onboarding_required",
        }
        for name in settings_read.SECTIONS:
            with self.subTest(section=name):
                data, result = self.result("get_settings", section=name)
                if name in needs:
                    self.assertIn(needs[name], str(result))
                else:
                    self.assertFalse(result["isError"], result)
                    self.assertEqual(data["section"], name)

    def test_the_areas_say_what_waits_for_approval(self):
        self.make_superuser()
        data, _ = self.result("get_settings")
        rules = next(r for r in data["data"] if r["screen"] == "task_rules")
        self.assertEqual(rules["sections"], ["automatic_tasks"])
        self.assertEqual(
            rules["changes"][0]["what"], ACTIONS["tasks.rule"].label
        )
        self.assertTrue(rules["changes"][0]["needs_approval"])
        self.assertNotIn("payout_codes", str(data))

    def test_an_area_that_is_off_shows_nothing_of_its_screens(self):
        self.make_superuser()
        TaskRuleSetting.objects.get_or_create(rule="reauth_character")
        AgentAreaSwitch.objects.filter(area=AgentArea.FREIGHT).update(
            enabled=False
        )
        data, _ = self.result("get_settings")
        shown = {row["screen"] for row in data["data"]}
        self.assertIn("guides", shown)
        self.assertNotIn("freight_routes", shown)
        _, result = self.result("get_settings", section="freight_limits")
        self.assertTrue(result["isError"])
        found, _ = self.result("find_settings", search="freight")
        self.assertEqual(found["data"], [])

    def test_a_setting_is_found_as_on_the_site(self):
        self.make_superuser()
        found, _ = self.result("find_settings", search="buyback")
        site = self.site(self.pilot, "manage/settings?q=buyback").json()
        self.assertTrue(site)
        self.assertEqual(
            [row["label"] for row in found["data"]],
            [row["label"] for row in site],
        )

    def test_an_undisclosed_campaign_is_never_found(self):
        self.make_superuser()
        now = timezone.now()
        for name, undisclosed in (("Quiet Storm", True), ("Loud", False)):
            Campaign.objects.create(
                name=name,
                slug=name.lower().replace(" ", "-"),
                short_code=name[:3].upper(),
                undisclosed=undisclosed,
                start_at=now,
                end_at=now + timedelta(days=9),
            )
        found, _ = self.result("find_settings", search="loud")
        self.assertIn("Loud", str(found["data"]))
        found, _ = self.result("find_settings", search="quiet")
        self.assertEqual(found["data"], [])

    def test_a_manager_reads_only_their_own_screens(self):
        tags = Group.objects.create(name="Taggers")
        self.pilot.groups.add(tags)
        with mock.patch.object(
            settings_read,
            "reachable_screens",
            return_value=[s for s in SCREENS if s.key == "post_tags"],
        ):
            data, _ = self.result("get_settings")
            self.assertEqual(
                [row["screen"] for row in data["data"]], ["post_tags"]
            )
            for section in ("guides", "esi_pilots", "mentors"):
                _, result = self.result("get_settings", section=section)
                self.assertTrue(result["isError"], section)
            # The screen's own endpoint still says who may read it.
            _, result = self.result("get_settings", section="post_tags")
            self.assertTrue(result["isError"])

    def test_a_pilot_who_manages_nothing_has_neither_tool(self):
        names = self.tool_names(self.key)
        self.assertNotIn("get_settings", names)
        self.assertNotIn("find_settings", names)
        self.assertIn("get_settings", pilot.ALL_TOOLS)

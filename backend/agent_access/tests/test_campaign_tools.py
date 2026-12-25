"""Campaigns by an assistant (#3850): a pilot's own part, and what managers
run, with the site's own checks and without a word about hidden ones."""

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.utils import timezone

from agent_access import campaign_manager_tools, campaign_tools
from agent_access.refusals import RuleRefused
from agent_access.site_calls import SiteRefused
from agent_access.tests.test_change_tools import ChangeCase
from app.testing import auth_headers
from campaigns.models import (
    Campaign,
    CampaignAdvantageReading,
    CampaignCoordinator,
    CampaignDoctrine,
    CampaignEnlistment,
    CampaignEvent,
    CampaignFitting,
    CampaignParty,
    CampaignRoleMember,
    CampaignStatus,
    CampaignStructure,
    CampaignSystem,
    CampaignWeekTarget,
)
from campaigns.tests.helpers import grant
from eveonline.models import EveCharacter
from feed.models import FeedMonitoredSystem
from fittings.models import EveDoctrine
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from manage_hub.assistant_actions import SUPERUSERS
from manage_hub.assistant_requests import THE_PILOT
from manage_hub.models import AssistantRequest
from posts.models import EvePost
from structures.models import EveStructureTimer
from universe.tests.test_universe import AMAMAKE, _system

KAMELA, HUOLA = 30003069, 30003067
NOWHERE = "Not found, or not something you may see on the site."
TOOLS = {
    tool.name: tool
    for tool in (
        *campaign_tools.CAMPAIGN_TOOLS,
        *campaign_manager_tools.CAMPAIGN_MANAGER_TOOLS,
    )
}


class CampaignCase(ChangeCase):
    """`self.pilot` is a member with no other role."""

    def setUp(self):
        super().setUp()
        self.main_in(self.pilot, 9100, 98000001)
        SyncCommand().handle()
        clear_feature_cache()
        for number, name in ((KAMELA, "Kamela"), (HUOLA, "Huola")):
            FeedMonitoredSystem.objects.update_or_create(
                solar_system_id=number, defaults={"name": name}
            )
        self.push = self.campaign(name="Push", slug="push", short_code="PSH")
        self.kamela = CampaignSystem.objects.create(
            campaign=self.push, solar_system_id=KAMELA, name="Kamela"
        )

    def manager(self, *permissions):
        """The pilot runs every campaign, or holds just these permissions."""
        # pylint: disable=access-member-before-definition
        grant(
            self.pilot, *(permissions or ("change_campaign", "view_campaign"))
        )
        self.pilot = User.objects.get(pk=self.pilot.pk)
        clear_feature_cache()

    def hidden(self, **fields):
        return self.campaign(
            name="Quiet",
            slug="quiet",
            short_code="QUI",
            undisclosed=True,
            **fields,
        )

    def approved(self, tool, **args):
        """What an approval saves: the same plan, worked out and saved."""
        plan = TOOLS[tool].plan(self.pilot, args)
        self.assertEqual(plan.now(), plan.before)
        plan.save()
        self.assertEqual(plan.now(), plan.after)
        return plan


class JoinTest(CampaignCase):
    def counting(self):
        enlistment = CampaignEnlistment.objects.get(user=self.pilot)
        return set(
            enlistment.characters.filter(
                included_until__isnull=True
            ).values_list("character__character_name", flat=True)
        )

    def test_joining_counts_every_character_of_the_pilot(self):
        done = self.change("join_campaign", slug="push", action="join")
        mine = set(
            EveCharacter.objects.filter(user=self.pilot).values_list(
                "character_name", flat=True
            )
        )
        self.assertEqual(self.counting(), mine)
        self.assertIn("First Pilot", done["now"])

    def test_a_preview_joins_nothing(self):
        self.preview("join_campaign", slug="push", action="join")
        self.assertFalse(CampaignEnlistment.objects.exists())

    def test_leaving_and_joining_again_keeps_the_digest_hour(self):
        CampaignEnlistment.objects.create(
            campaign=self.push, user=self.pilot, digest_hour=7
        )
        done = self.change("join_campaign", slug="push", action="leave")
        self.assertEqual(done["now"], "not in the campaign")
        self.refused(
            "nothing to change", "join_campaign", slug="push", action="leave"
        )
        self.change("join_campaign", slug="push", action="join")
        self.assertEqual(CampaignEnlistment.objects.get().digest_hour, 7)

    def test_a_character_stops_counting_and_counts_again(self):
        self.change("join_campaign", slug="push", action="join")
        for action, counts in (
            ("stop_counting", False),
            ("count_character", True),
        ):
            self.change(
                "join_campaign",
                slug="push",
                action=action,
                character="First Pilot",
            )
            self.assertEqual("First Pilot" in self.counting(), counts)

    def test_only_the_pilots_own_characters(self):
        other = User.objects.create(username="other")
        EveCharacter.objects.create(
            character_id=9777, character_name="Not Mine", user=other
        )
        self.change("join_campaign", slug="push", action="join")
        _, result = self.result(
            "join_campaign",
            slug="push",
            action="stop_counting",
            character="Not Mine",
        )
        self.assertTrue(result["isError"])

    def test_a_hidden_campaign_answers_like_none(self):
        hidden = self.hidden()
        self.campaign(
            name="Draft",
            slug="draft",
            short_code="DRA",
            status=CampaignStatus.DRAFT,
        )
        answers = {
            self.refused(
                "the site said no", "join_campaign", slug=slug, action="join"
            )
            for slug in ("quiet", hidden.public_key, "draft", "nothing")
        }
        self.assertEqual(len(answers), 1)
        self.assertIn(NOWHERE, answers.pop())


class ReportTest(CampaignCase):
    REPORT = {
        "slug": "push",
        "report": "advantage",
        "system": "Kamela",
        "ours": 40,
        "theirs": 12.5,
    }

    def test_a_report_is_the_pilots(self):
        self.change("join_campaign", slug="push", action="join")
        done = self.change("report_campaign_system", **self.REPORT)
        reading = CampaignAdvantageReading.objects.get()
        self.assertEqual(
            (reading.reported_by, reading.our_pct, reading.enemy_pct),
            (self.pilot, 40, 12.5),
        )
        self.assertEqual(done["now"], "reported: ours 40%, theirs 12.5%")

    def test_a_report_far_from_the_others_is_held_back(self):
        self.change("join_campaign", slug="push", action="join")
        CampaignAdvantageReading.objects.create(
            campaign_system=self.kamela,
            reported_by=User.objects.create(username="other"),
            our_pct=95,
            enemy_pct=0,
            status="accepted",
        )
        done = self.change("report_campaign_system", **self.REPORT)
        self.assertIn("held back", done["now"])

    def test_only_pilots_of_the_campaign_report(self):
        text = self.refused(
            "the site said no", "report_campaign_system", **self.REPORT
        )
        self.assertIn("Join it first", text)


class GangTest(CampaignCase):
    GANG = {
        "slug": "push",
        "action": "start",
        "ships": "Rifters",
        "system": "kamela",
        "note": "Going now",
    }

    def test_a_gang_is_told_to_the_campaign(self):
        self.change("join_campaign", slug="push", action="join")
        self.approved("start_gang", **self.GANG)
        event = CampaignEvent.objects.get()
        self.assertEqual(
            (event.user, event.campaign_system, event.body),
            (self.pilot, self.kamela, "Going now"),
        )

    def test_a_system_that_isnt_the_campaigns_is_refused(self):
        self.change("join_campaign", slug="push", action="join")
        with self.assertRaises(RuleRefused):
            self.approved("start_gang", **{**self.GANG, "system": "Huola"})
        self.assertFalse(CampaignEvent.objects.exists())

    def test_only_pilots_of_the_campaign_start_one(self):
        with self.assertRaises(SiteRefused):
            self.approved("start_gang", **self.GANG)


class DetailsTest(CampaignCase):
    def setUp(self):
        super().setUp()
        self.manager()

    def test_a_name_and_a_description(self):
        self.change(
            "change_campaign_details",
            slug="push",
            action="rename",
            name="Winter  Push",
        )
        self.change(
            "change_campaign_details",
            slug="push",
            action="describe",
            description="Line one\n\nLine two",
        )
        self.push.refresh_from_db()
        self.assertEqual(self.push.name, "Winter Push")
        self.assertEqual(self.push.description_md, "Line one\n\nLine two")

    def test_dates_are_eve_time(self):
        done = self.change(
            "change_campaign_details",
            slug="push",
            action="move_dates",
            end="2099-01-31 18:05",
        )
        self.push.refresh_from_db()
        self.assertEqual(
            f"{self.push.end_at:%Y-%m-%d %H:%M %Z}", "2099-01-31 18:05 UTC"
        )
        self.assertIn("2099-01-31 18:05", done["now"])

    def test_dates_never_start_or_close_a_campaign(self):
        # The site does it by itself within minutes of the date.
        past = f"{timezone.now() + timedelta(minutes=5):%Y-%m-%d %H:%M}"
        text = self.refused(
            "a value that fits",
            "change_campaign_details",
            slug="push",
            action="move_dates",
            end=past,
        )
        self.assertIn("change_campaign_status", text)
        Campaign.objects.update(
            status=CampaignStatus.SCHEDULED,
            start_at=timezone.now() + timedelta(days=3),
        )
        self.refused(
            "a value that fits",
            "change_campaign_details",
            slug="push",
            action="move_dates",
            start=past,
        )

    def test_a_hidden_campaign_answers_like_none_to_its_managers(self):
        self.hidden()
        answers = {
            self.refused(
                "the site said no",
                "change_campaign_details",
                slug=slug,
                action="rename",
                name="New",
            )
            for slug in ("quiet", "nothing")
        }
        self.assertEqual(len(answers), 1)


class ManagerTest(CampaignCase):
    """Whoever makes campaigns runs their own, and no other."""

    def test_a_creator_changes_only_their_own_campaign(self):
        self.manager("add_campaign", "view_campaign")
        self.campaign(
            name="Mine", slug="mine", short_code="MIN", created_by=self.pilot
        )
        self.change(
            "change_campaign_details",
            slug="mine",
            action="rename",
            name="Ours",
        )
        self.refused(
            "the site said no",
            "change_campaign_details",
            slug="push",
            action="rename",
            name="Ours",
        )
        self.assertEqual(Campaign.objects.get(slug="push").name, "Push")

    def test_managers_read_the_settings_and_pilots_dont(self):
        for section in ("settings", "posts", "roles"):
            _, result = self.result(
                "get_campaign", slug="push", section=section
            )
            self.assertTrue(result["isError"], section)
        self.manager()
        for section in ("settings", "posts", "roles"):
            _, result = self.result(
                "get_campaign", slug="push", section=section
            )
            self.assertFalse(result["isError"], result)


class PlanTest(CampaignCase):
    def setUp(self):
        super().setUp()
        self.manager()
        self.doctrine = EveDoctrine.objects.create(
            name="Rifters", type="non_strategic", description=""
        )

    def plan(self, action, **args):
        return self.change(
            "change_campaign_plan", slug="push", action=action, **args
        )

    def no_plan(self, rule, action, **args):
        return self.refused(
            rule, "change_campaign_plan", slug="push", action=action, **args
        )

    def test_a_system_comes_changes_goes_and_comes_back(self):
        self.plan("add_system", system="huola", goal="take")
        self.plan(
            "change_system",
            system="Huola",
            priority="high",
            warzone_objective=True,
        )
        huola = CampaignSystem.objects.get(solar_system_id=HUOLA)
        self.assertEqual(
            (huola.goal, huola.priority, huola.is_fw_objective),
            ("take", "high", True),
        )
        self.plan("retire_system", system="Huola")
        huola.refresh_from_db()
        self.assertIsNotNone(huola.retired_at)
        self.plan("add_system", system="Huola")
        huola.refresh_from_db()
        self.assertIsNone(huola.retired_at)

    def test_a_system_outside_the_warzone_is_refused(self):
        _system(AMAMAKE, "Amamake")
        FeedMonitoredSystem.objects.filter(solar_system_id=AMAMAKE).delete()
        text = self.no_plan("the site said no", "add_system", system="Amamake")
        self.assertIn("Amamake is not a warzone system", text)

    def structure(self, **fields):
        return {
            "structure": "Kamela - Bad Fort",
            "structure_type": "fortizar",
            "system": "Kamela",
            "alliance": "Bad Alliance",
            **fields,
        }

    def test_a_structure_is_added_once(self):
        with mock.patch("structures.reported._esi_ids", return_value={}):
            self.plan("add_structure", **self.structure(reinforce_hour=19))
            self.no_plan(
                "a value that fits", "add_structure", **self.structure()
            )
        saved = CampaignStructure.objects.get()
        self.assertEqual(
            (saved.alliance_name, saved.reinforce_hour, saved.created_by),
            ("Bad Alliance", 19, self.pilot),
        )

    def test_an_owner_who_is_no_enemy_must_be_confirmed(self):
        CampaignParty.objects.create(
            campaign=self.push,
            kind="alliance",
            side="enemy",
            name="Worse Alliance",
            alliance_id=99000009,
        )
        with mock.patch("structures.reported._esi_ids", return_value={}):
            text = self.no_plan(
                "the site said no", "add_structure", **self.structure()
            )
            self.assertIn("not one of this campaign's enemies", text)
            self.plan("add_structure", **self.structure(not_an_enemy=True))

    def timer(self, **fields):
        return EveStructureTimer.objects.create(
            **{
                "name": "Bad Fort",
                "state": "armor",
                "type": "fortizar",
                "timer": timezone.now() + timedelta(days=1),
                "system_name": "Kamela",
                "corporation_name": "Bad Corp",
                **fields,
            }
        )

    def test_a_timer_is_added(self):
        timer = self.timer(created_by=self.pilot)
        with mock.patch("structures.reported._esi_ids", return_value={}):
            self.plan("add_timer", timer_id=timer.id)
        timer.refresh_from_db()
        self.assertEqual(timer.campaign, self.push)

    def test_a_timer_never_writes_over_a_structure(self):
        CampaignStructure.objects.create(
            campaign=self.push,
            name="Bad Fort",
            structure_type="fortizar",
            system_name="Kamela",
            solar_system_id=KAMELA,
            corporation_name="Real Corp",
        )
        timer = self.timer(created_by=self.pilot)
        with mock.patch("structures.reported._esi_ids", return_value={}):
            self.no_plan("a value that fits", "add_timer", timer_id=timer.id)
        self.assertEqual(
            CampaignStructure.objects.get().corporation_name, "Real Corp"
        )

    def test_another_campaigns_timer_answers_like_none(self):
        hidden = self.timer(campaign=self.hidden())
        with mock.patch("structures.reported._esi_ids", return_value={}):
            answers = {
                self.no_plan("the site said no", "add_timer", timer_id=number)
                for number in (hidden.id, 999_999)
            }
        self.assertEqual(len(answers), 1)

    def test_a_doctrine_brings_its_fits(self):
        self.fit("Brawler")
        done = self.plan("add_doctrine", doctrine_id=self.doctrine.id)
        self.assertIn("Brawler", done["now"])
        self.assertTrue(CampaignDoctrine.objects.exists())

    def test_a_fit_is_added_and_hidden(self):
        fit = self.fit("Kiter")
        self.plan("add_fit", fitting_id=fit.id, fit_role="Tackle")
        self.plan("hide_fit", fitting_id=fit.id)
        row = CampaignFitting.objects.get(fitting=fit)
        self.assertEqual((row.role_label, row.enabled), ("Tackle", False))

    def test_a_post_is_added_pinned_and_removed(self):
        post = EvePost.objects.create(
            title="Week one",
            state="published",
            content="",
            user=self.pilot,
            date_posted=timezone.now(),
        )
        self.plan("add_post", post_id=post.pk)
        done = self.plan("pin_post", post_id=post.pk)
        self.assertEqual(done["now"], "“Week one” (first)")
        self.plan("unpin_post")
        done = self.plan("remove_post", post_id=post.pk)
        self.assertEqual(done["now"], "no posts")

    def test_a_hidden_campaigns_post_answers_like_none(self):
        post = EvePost.objects.create(
            title="Quiet news",
            state="published",
            content="",
            user=self.pilot,
            date_posted=timezone.now(),
            campaign=self.hidden(),
        )
        answers = {
            self.no_plan("the site said no", "add_post", post_id=number)
            for number in (post.pk, 999_999)
        }
        self.assertEqual(len(answers), 1)

    def test_a_proposed_target_is_accepted_or_changed(self):
        CampaignSystem.objects.update(goal="recon")
        self.plan("propose_targets")
        target = CampaignWeekTarget.objects.first()
        self.assertTrue(target.proposed)
        self.plan("set_target", target_id=target.id)
        done = self.plan("set_target", target_id=target.id, target=1_234_567)
        self.assertIn("1,234,567", done["now"])
        self.plan("set_target", target_id=target.id, target=9)
        target.refresh_from_db()
        self.assertEqual((target.target, target.proposed), (9, False))


class OrderTest(CampaignCase):
    def setUp(self):
        super().setUp()
        self.manager()

    def test_an_order_is_a_draft_until_it_is_published(self):
        self.change(
            "write_commander_order",
            slug="push",
            action="write",
            text="Take Kamela tonight",
        )
        self.push.refresh_from_db()
        self.assertTrue(self.push.commander_order_is_draft)
        self.approved("publish_commander_order", slug="push", action="publish")
        self.push.refresh_from_db()
        self.assertFalse(self.push.commander_order_is_draft)
        self.assertEqual(self.push.commander_order_text, "Take Kamela tonight")

    def test_the_preview_says_when_a_published_order_goes_away(self):
        Campaign.objects.update(
            commander_order_text="Old", commander_order_is_draft=False
        )
        preview = self.preview(
            "write_commander_order", slug="push", action="write", text="New"
        )
        self.assertIn("Pilots stop seeing", preview["effect"])
        self.assertEqual(preview["current"], "published: Old")

    def test_an_empty_order_is_not_published(self):
        with self.assertRaises(SiteRefused):
            self.approved(
                "publish_commander_order", slug="push", action="publish"
            )


class PeopleTest(CampaignCase):
    def setUp(self):
        super().setUp()
        self.manager()
        self.friend = EveCharacter.objects.create(
            character_id=9555, character_name="Good Friend"
        )
        queue = mock.patch("campaigns.tasks.sync_campaign_roles.delay")
        self.queue = queue.start()
        self.addCleanup(queue.stop)

    def people(self, action, name="good friend", **args):
        return self.approved(
            "change_campaign_people",
            slug="push",
            action=action,
            character=name,
            **args,
        )

    def test_a_coordinator_comes_and_goes(self):
        plan = self.people("invite_coordinator")
        self.assertEqual((plan.before, plan.after), ("nobody", "Good Friend"))
        self.assertEqual(CampaignCoordinator.objects.get().character_id, 9555)
        self.people("remove_coordinator")
        self.assertFalse(CampaignCoordinator.objects.exists())

    def test_a_role_member_comes_and_goes(self):
        self.people("add_role_member", role="recon")
        self.assertEqual(CampaignRoleMember.objects.get().character_id, 9555)
        self.people("remove_role_member", role="recon")
        self.assertFalse(CampaignRoleMember.objects.exists())

    def test_working_it_out_tells_nobody(self):
        with mock.patch("notifications.service.notify_user") as told:
            for action, extra in (
                ("invite_coordinator", {}),
                ("add_role_member", {"role": "recon"}),
            ):
                TOOLS["change_campaign_people"].plan(
                    self.pilot,
                    {
                        "slug": "push",
                        "action": action,
                        "character": "Good Friend",
                        **extra,
                    },
                )
        told.assert_not_called()
        self.queue.assert_not_called()
        self.assertFalse(CampaignCoordinator.objects.exists())
        self.assertFalse(CampaignRoleMember.objects.exists())


class StatusTest(CampaignCase):
    def setUp(self):
        super().setUp()
        self.manager("change_campaign", "add_campaign", "view_campaign")

    def status(self, action, slug="push", **args):
        return self.approved(
            "change_campaign_status", slug=slug, action=action, **args
        )

    def test_a_new_campaign_is_a_draft_and_then_goes_live(self):
        self.status(
            "create",
            slug="spring-push",
            name="Spring Push",
            kind="faction_warfare",
            start="2099-03-01 11:00",
            end="2099-04-01 11:00",
            systems="Kamela, huola",
        )
        made = Campaign.objects.get(slug="spring-push")
        self.assertEqual(made.status, CampaignStatus.DRAFT)
        self.assertEqual(made.systems.count(), 2)
        self.status("go_live", slug="spring-push")
        made.refresh_from_db()
        self.assertEqual(made.status, CampaignStatus.SCHEDULED)

    def test_a_slug_that_cant_be_used(self):
        self.hidden()
        new = {
            "action": "create",
            "name": "Next",
            "kind": "strategic",
            "start": "2099-03-01 11:00",
            "end": "2099-04-01 11:00",
        }
        for slug in ("Bad Slug", "a--b", ""):
            self.refused(
                "a value that fits",
                "change_campaign_status",
                slug=slug,
                **new,
            )
        answers = {
            self.refused(
                "the site said no",
                "change_campaign_status",
                slug=slug,
                **new,
            )
            for slug in ("quiet", "push")
        }
        self.assertEqual(len(answers), 1)

    def test_pause_resume_and_close(self):
        for action, status in (
            ("pause", CampaignStatus.PAUSED),
            ("resume", CampaignStatus.ACTIVE),
            ("close", CampaignStatus.COMPLETED),
        ):
            self.status(action)
            self.push.refresh_from_db()
            self.assertEqual(self.push.status, status)

    def test_a_closed_campaign_doesnt_go_live_again(self):
        Campaign.objects.update(status=CampaignStatus.COMPLETED)
        with self.assertRaises(RuleRefused):
            self.status("go_live")

    def test_hiding_works_and_showing_is_not_offered(self):
        self.status("hide")
        self.push.refresh_from_db()
        self.assertTrue(self.push.undisclosed)
        self.assertNotIn("show", TOOLS["change_campaign_status"].actions)


class ApprovalTest(CampaignCase):
    """What waits for a person is filed for the right one."""

    def filed(self, tool, **args):
        preview = self.preview(tool, **args)
        data, result = self.result(tool, **args, **self.confirmed(preview))
        self.assertFalse(result["isError"], result)
        self.assertFalse(data["saved"])
        return AssistantRequest.objects.get(pk=data["request"])

    def approve(self, request, user):
        url = f"/api/manage/requests/{request.pk}"
        page = self.client.get(url, **auth_headers(user)).json()
        return self.client.post(
            f"{url}/approve",
            {
                "changes": [
                    {"id": row["id"], "now": row["now"]}
                    for row in page.get("changes", [{"id": 1, "now": ""}])
                ]
            },
            content_type="application/json",
            **auth_headers(user),
        )

    def test_the_pilot_approves_their_own_gang(self):
        self.change("join_campaign", slug="push", action="join")
        request = self.filed(
            "start_gang", slug="push", action="start", ships="Rifters"
        )
        self.assertEqual(request.approver_group, THE_PILOT)
        self.assertFalse(CampaignEvent.objects.exists())
        answer = self.approve(request, self.pilot)
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(CampaignEvent.objects.get().user, self.pilot)

    def test_a_superuser_closes_a_campaign_a_manager_asked_for(self):
        boss = self.superuser()
        self.manager()
        request = self.filed(
            "change_campaign_status", slug="push", action="close"
        )
        self.assertEqual(request.approver_group, SUPERUSERS)
        self.push.refresh_from_db()
        self.assertEqual(self.push.status, CampaignStatus.ACTIVE)
        self.assertNotEqual(self.approve(request, self.pilot).status_code, 200)
        answer = self.approve(request, boss)
        self.assertEqual(answer.status_code, 200, answer.content)
        self.push.refresh_from_db()
        self.assertEqual(self.push.status, CampaignStatus.COMPLETED)

    def test_a_request_about_a_hidden_campaign_loses_its_name(self):
        self.superuser()
        self.manager()
        self.filed("change_campaign_status", slug="push", action="close")
        data, _ = self.result("list_requests")
        self.assertIn("Push", str(data))
        Campaign.objects.update(undisclosed=True)
        data, _ = self.result("list_requests")
        self.assertNotIn("Push", str(data))

    def test_only_who_runs_every_campaign_asks_for_a_new_one(self):
        self.manager("add_campaign", "view_campaign")
        self.campaign(
            name="Mine", slug="mine", short_code="MIN", created_by=self.pilot
        )
        text = self.refused(
            "the site said no",
            "change_campaign_status",
            slug="next",
            action="create",
            name="Next",
            kind="strategic",
            start="2099-03-01 11:00",
            end="2099-04-01 11:00",
        )
        self.assertIn("make this one on the site", text)

    def test_these_never_save_on_the_assistants_word(self):
        waits = {
            f"{tool.name}.{name}"
            for tool in TOOLS.values()
            for name, action in tool.actions.items()
            if action.mode != "right_away"
        }
        self.assertEqual(
            {name.split(".")[0] for name in waits},
            {
                "start_gang",
                "publish_commander_order",
                "change_campaign_people",
                "change_campaign_status",
            },
        )

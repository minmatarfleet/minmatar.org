"""The tools for what happened in a fight (#3850, step 4): sorting a past
fleet's fights, battle reports, and a pasted combat log."""

from datetime import timedelta
from pathlib import Path
from unittest import mock

from django.utils import timezone

from agent_access import fight_tools, fleet_tools
from agent_access.models import AgentChange
from agent_access.tests.test_fleet_tools import FleetCase
from battlereports.models import BattleReport, BattleReportVisibility
from battlereports.services import build
from battlereports.tests.test_battle_reports import (
    DAL,
    FLEET,
    THEM,
    names,
    systems,
    type_names,
)
from campaigns.models import CampaignBattle
from combatlog.models import CombatLog
from feed.helpers.fleet_pilots import invalidate_fleet_pilot_cache
from fleets.helpers.fights import timeline as fights
from fleets.models import (
    EveFleetBattleSegment,
    EveFleetFightEdit,
    EveFleetInstance,
)
from fleets.test_battle_report import killmail as group_killmail
from fleets.test_fight_timeline import killmail, member

SORT = "sort_fleet_fights"
REPORT = "make_battle_report"
LOG = Path("combatlog/testdata/PveTest.txt")


class SortFightsTest(FleetCase):
    """A fleet from yesterday with two fights, 20 minutes apart."""

    def setUp(self):
        super().setUp()
        invalidate_fleet_pilot_cache()
        mock.patch(
            "fleets.helpers.fights.collect.resolve_entity_names",
            lambda ids: {},
        ).start()
        self.began = (timezone.now() - timedelta(days=1)).replace(
            microsecond=0
        )
        self.op = self.past_fleet(self.pilot, 1)
        for index in range(5):
            killmail(
                100 + index,
                self.at(10 + index),
                victim=4000 + index,
                attackers=[2001, 2002, 5000 + index],
            )
        for index in range(4):
            killmail(
                200 + index,
                self.at(35 + index),
                victim=2001 + index % 3,
                attackers=[6000, 6001],
            )
        fights.rebuild(self.op)

    def at(self, minutes):
        return self.began + timedelta(minutes=minutes)

    def past_fleet(self, creator, instance_id, **fields):
        fleet = self.fleet(
            creator, start_time=self.began, status="complete", **fields
        )
        instance = EveFleetInstance.objects.create(
            id=instance_id, eve_fleet=fleet
        )
        EveFleetInstance.objects.filter(pk=instance.pk).update(
            start_time=self.began,
            end_time=self.at(50),
            last_updated=self.at(50),
        )
        for pilot in (2001, 2002, 2003):
            member(instance, pilot, self.began, self.at(50))
        return fleet

    def rounds(self):
        data = self.data(
            self.key, "get_fleet", fleet_id=self.op.pk, section="fights"
        )
        return data["rounds"]

    def args(self, action, **more):
        return {"fleet_id": self.op.pk, "action": action, **more}

    def ends(self):
        first, second = self.rounds()
        return {"start": first["start"], "end": second["end"]}

    def test_two_fights_become_one_and_two_again(self):
        self.change(SORT, **self.args("merge", **self.ends()))
        self.assertEqual(len(self.rounds()), 1)

        edit = EveFleetFightEdit.objects.get()
        self.change(SORT, **self.args("undo", edit_id=edit.pk))
        self.assertEqual(len(self.rounds()), 2)

    def test_a_fight_is_split_at_one_of_its_gaps_only(self):
        self.change(SORT, **self.args("merge", **self.ends()))
        gap = self.rounds()[0]["split_gaps"][0]["at"]
        wrong = f"{self.at(11):%Y-%m-%d %H:%M:%S}"
        _, result = self.result(SORT, **self.args("split", start=wrong))
        self.assertTrue(result["isError"])
        self.assertIn(gap[11:19], result["content"][0]["text"])

        self.change(SORT, **self.args("split", start=gap))
        self.assertEqual(len(self.rounds()), 2)

    def test_reset_takes_every_edit_off(self):
        self.change(SORT, **self.args("merge", **self.ends()))
        self.change(SORT, **self.args("reset"))
        self.assertFalse(EveFleetFightEdit.objects.exists())
        self.assertEqual(len(self.rounds()), 2)

    def test_times_that_are_no_fight_are_refused_with_the_fights(self):
        args = self.args(
            "merge",
            start=f"{self.at(1):%Y-%m-%d %H:%M:%S}",
            end=f"{self.at(45):%Y-%m-%d %H:%M:%S}",
        )
        _, result = self.result(SORT, **args)
        self.assertTrue(result["isError"])
        self.assertIn(f"{self.at(10):%H:%M:%S}", result["content"][0]["text"])
        self.assertFalse(EveFleetFightEdit.objects.exists())

    def test_a_part_is_named_and_loses_its_name(self):
        self.change(
            SORT, **self.args("name", name="Gate brawl", **self.ends())
        )
        self.assertEqual(
            EveFleetBattleSegment.objects.get().name, "Gate brawl"
        )
        self.change(SORT, **self.args("remove_name", name="Gate brawl"))
        self.assertFalse(EveFleetBattleSegment.objects.exists())

    def test_only_the_fc_sorts_them(self):
        ends = self.ends()
        self.op = self.past_fleet(self.member("other"), 2)
        text = self.refused(
            "the site said no", SORT, **self.args("merge", **ends)
        )
        self.assertIn(fleet_tools.NOT_THE_FC, text)

    def test_a_private_fleet_and_one_still_out_are_refused(self):
        ends = self.ends()
        EveFleetInstance.objects.update(
            end_time=None, last_updated=timezone.now()
        )
        text = self.refused(
            "the site said no", SORT, **self.args("merge", **ends)
        )
        self.assertIn("still out", text)
        type(self.op).objects.update(invite_only=True)
        _, result = self.result(SORT, **self.args("merge", **ends))
        self.assertTrue(result["isError"])
        self.assertFalse(EveFleetFightEdit.objects.exists())


class BattleReportTest(FleetCase):
    """Any pilot who sees fleets makes one; only its creator changes it."""

    def setUp(self):
        super().setUp()
        systems()
        for target, value in (
            ("fleets.helpers.fights.collect.resolve_entity_names", names),
            ("fleets.helpers.fights.battle.resolve_type_names", type_names),
        ):
            mock.patch(target, value).start()
        self.build = mock.patch(
            "battlereports.tasks.build_battle_report.delay"
        ).start()
        self.pilot.user_permissions.clear()
        self.began = timezone.now() - timedelta(hours=3)

    def at(self, minutes):
        return self.began + timedelta(minutes=minutes)

    def args(self, **more):
        return {
            "action": "create",
            "title": "Dal brawl",
            "systems": "Dal",
            "start": f"{self.at(0):%Y-%m-%d %H:%M}",
            "end": f"{self.at(40):%Y-%m-%d %H:%M}",
            **more,
        }

    def report(self, creator=None, **fields):
        return BattleReport.objects.create(
            **{
                "title": "Old brawl",
                "created_by": creator or self.pilot,
                "visibility": BattleReportVisibility.MEMBERS,
                **fields,
            }
        )

    def test_a_line_pilot_makes_one_for_members(self):
        data = self.change(REPORT, **self.args())
        report = BattleReport.objects.get()
        self.assertEqual(
            (report.title, report.created_by, report.visibility),
            ("Dal brawl", self.pilot, BattleReportVisibility.MEMBERS),
        )
        self.assertEqual(report.sources["fights"][0]["systems"], [DAL])
        self.assertEqual(data["slug"], report.slug)
        self.assertTrue(data["url"].endswith(f"/brs/{report.slug}/"))

    def test_a_preview_makes_none(self):
        self.preview(REPORT, **self.args())
        self.assertFalse(BattleReport.objects.exists())

    def test_a_system_nobody_knows_no_source_and_the_future_are_refused(self):
        later = f"{timezone.now() + timedelta(hours=1):%Y-%m-%d %H:%M}"
        for args in (
            self.args(systems="Nowhere"),
            self.args(end=later),
            {"action": "create", "title": "Empty"},
            {"action": "create", "url": "https://example.com/"},
        ):
            with self.subTest(args=args):
                _, result = self.result(REPORT, **args)
                self.assertTrue(result["isError"])
        self.assertFalse(BattleReport.objects.exists())

    def test_the_creator_edits_and_undo_has_the_old(self):
        report = self.report()
        self.change(
            REPORT, action="edit", slug=report.slug, title="New", who="anyone"
        )
        report.refresh_from_db()
        self.assertEqual(report.title, "New")
        self.assertEqual(report.visibility, fight_tools.WHO["anyone"])
        self.assertEqual(
            AgentChange.objects.latest("pk").old["title"], "Old brawl"
        )

    def test_someone_elses_is_refused(self):
        report = self.report(self.member("other"))
        text = self.refused(
            "the site said no",
            REPORT,
            action="edit",
            slug=report.slug,
            title="Mine",
        )
        self.assertNotIn("Old brawl", text)
        report.refresh_from_db()
        self.assertEqual(report.title, "Old brawl")

    def test_one_of_an_undisclosed_campaign_isnt_there(self):
        report = self.report()
        CampaignBattle.objects.create(
            campaign=self.campaign(undisclosed=True),
            battle_report=report,
            started_at=self.at(0),
            ended_at=self.at(5),
        )
        text = self.refused(
            "the site said no",
            REPORT,
            action="edit",
            slug=report.slug,
            title="x",
        )
        self.assertNotIn("campaign", text.lower())

    def test_a_group_moves_to_another_side_and_back(self):
        for index in range(4):
            group_killmail(
                900 + index,
                self.at(5 + index),
                (4000 + index, THEM),
                [(2001, FLEET), (2002, FLEET)],
                system=DAL,
            )
        group_killmail(
            910, self.at(10), (2003, FLEET), [(4100, THEM)], system=DAL
        )
        self.change(REPORT, **self.args())
        report = BattleReport.objects.get()
        early = self.refused(
            "the site said no", REPORT, action="reset_sides", slug=report.slug
        )
        self.assertIn("isn't built yet", early)
        with mock.patch.object(build, "backfill_system_window"):
            build.build(report, sleep_seconds=0)

        preview = self.preview(
            REPORT,
            action="move_group",
            slug=report.slug,
            group=str(THEM),
            side=1,
        )
        self.assertTrue(preview["current"].startswith("automatic, side 1"))
        self.change(
            REPORT,
            action="move_group",
            slug=report.slug,
            group=str(THEM),
            side=1,
        )
        report.refresh_from_db()
        self.assertTrue(report.sides)
        self.change(REPORT, action="reset_sides", slug=report.slug)
        report.refresh_from_db()
        self.assertFalse(report.sides)


class CombatLogTest(FleetCase):
    def test_a_pasted_log_reads_as_on_the_site_and_is_kept_nowhere(self):
        log = LOG.read_text(encoding="utf-8")[:40_000]
        data, _ = self.result("analyze_combat_log", log=log)
        site = self.client.post(
            "/api/combatlog", data=log, content_type="text/plain"
        ).json()
        self.assertGreater(data["damage_taken"], 0)
        for field in ("logged_events", "damage_done", "damage_taken"):
            self.assertEqual(data[field], site[field])
        self.assertEqual(CombatLog.objects.count(), 0)

    def test_text_that_is_no_log_is_refused(self):
        text = self.error(self.key, "analyze_combat_log", log="hello")
        self.assertIn("no combat", text)

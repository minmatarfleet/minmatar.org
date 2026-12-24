"""Structure timers and reports by an assistant (#3850): the site's own
checks, an exact preview, and no hint of a structure the pilot can't see."""

from datetime import timedelta
from unittest import mock

from django.utils import timezone

from agent_access import structure_tools
from agent_access.models import AgentChange
from agent_access.tests.test_affiliation_tools import AffiliationCase
from agent_access.tests.test_change_tools import ChangeCase
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from intel.constants import INTEL_SCOUTS_CODE
from manage_hub.models import AssistantRequest
from moons.parser import MoonParsingResult
from structures.models import EveStructure, EveStructureTimer
from universe.tests.test_universe import AMAMAKE, _system

FORTIZAR, ASTRAHUS = 35833, 35832
MOONS = (
    "Moon\tMoon Product\tQuantity\tOre TypeID\tSolarSystemID\tPlanetID\t"
    "MoonID\n"
    "Amamake V - Moon 2\n"
    "\tBitumens\t0.54\t45492\t30002537\t40161465\t40161467\n"
    "\tSylvite\t0.25\t45491\t30002537\t40161465\t40161467\n"
    "Amamake V - Moon 3\n"
    "\tBitumens\t0.28\t45492\t30002537\t40161465\t40161468\n"
)


class StructureCase(ChangeCase):
    """`self.pilot` is a member with no other role."""

    def setUp(self):
        super().setUp()
        _system(AMAMAKE, "Amamake")
        self.main_in(self.pilot, 9100, 98000001)
        # The Alliance's own features, now that its affiliation exists.
        SyncCommand().handle()
        clear_feature_cache()
        # ESI knows nobody.
        esi = mock.patch("structures.reported._esi_ids", return_value={})
        esi.start()
        self.addCleanup(esi.stop)
        self.when = (timezone.now() + timedelta(days=2)).replace(
            second=0, microsecond=0
        )

    def tribe_member(self, code):
        AffiliationCase.join(self.pilot, code)
        SyncCommand().handle()
        clear_feature_cache()

    def structure(self, pk=1001, **fields):
        return EveStructure.objects.create(
            **{
                "id": pk,
                "system_id": AMAMAKE,
                "system_name": "Amamake",
                "type_id": FORTIZAR,
                "type_name": "Fortizar",
                "name": "Amamake - Bad Fort",
                "visibility": EveStructure.VISIBILITY_ALLIANCE,
                "source": EveStructure.SOURCE_REPORTED,
                **fields,
            }
        )


class TimerTest(StructureCase):
    def timer(self, **fields):
        return {
            "state": "armor",
            "structure": "fortizar",
            "name": "Bad Fort",
            "system": "Amamake",
            "time": f"{self.when:%Y-%m-%d %H:%M}",
            "corporation": "Bad Corp",
            **fields,
        }

    def test_a_typed_timer_is_saved_as_previewed(self):
        done = self.change("add_timer", **self.timer())
        saved = EveStructureTimer.objects.get()
        self.assertEqual(saved.timer, self.when)
        self.assertEqual(saved.created_by, self.pilot)
        self.assertEqual(saved.system_name, "Amamake")
        self.assertIn(f"{self.when:%Y-%m-%d %H:%M} EVE time", done["now"])
        self.assertIn("owner: Bad Corp", done["now"])

    def test_a_pasted_timer_is_read_as_on_the_site(self):
        self.change(
            "add_timer",
            state="hull",
            structure="astrahus",
            corporation="Bad Corp",
            paste="Amamake - Worse Fort\n0 m\nReinforced until "
            f"{self.when:%Y.%m.%d %H:%M:%S}",
        )
        saved = EveStructureTimer.objects.get()
        self.assertEqual(
            (saved.name, saved.system_name, saved.timer, saved.state),
            ("Worse Fort", "Amamake", self.when, "hull"),
        )

    def test_a_preview_saves_nothing(self):
        self.preview("add_timer", **self.timer())
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_the_sites_own_refusals_come_with_the_preview(self):
        self.change("add_timer", **self.timer())
        for problem, fields in {
            "Already reported": {},
            "in the past": {"time": "2020-01-01 10:00"},
            "unknown solar system": {"system": "Nowhere"},
            "corporation that owns": {"corporation": " "},
        }.items():
            with self.subTest(problem=problem):
                text = self.refused(
                    "the site said no", "add_timer", **self.timer(**fields)
                )
                self.assertIn(problem, text)
        self.assertEqual(EveStructureTimer.objects.count(), 1)

    def test_a_time_that_cant_be_read_is_refused(self):
        for wrong in ("tomorrow", "9999-12-31 23:59"):
            self.refused(
                "a value that fits", "add_timer", **self.timer(time=wrong)
            )

    def test_a_fit_is_checked_as_text(self):
        self.refused(
            "clean text",
            "add_timer",
            **self.timer(fitting="@everyone http://evil.example/x"),
        )

    def test_a_paste_and_typed_fields_are_not_mixed(self):
        self.refused(
            "a value that fits", "add_timer", **self.timer(paste="Amamake - X")
        )

    def test_a_timer_goes_under_its_campaign(self):
        campaign = self.campaign(name="Push", slug="push")
        self.change("add_timer", **self.timer(campaign="push"))
        self.assertEqual(EveStructureTimer.objects.get().campaign, campaign)

    def test_an_undisclosed_campaign_answers_like_none(self):
        self.campaign(name="Quiet", slug="quiet", undisclosed=True)
        quiet = self.refused(
            "the site said no", "add_timer", **self.timer(campaign="quiet")
        )
        none = self.refused(
            "the site said no", "add_timer", **self.timer(campaign="nothing")
        )
        self.assertEqual(quiet, none)


class ReportTest(StructureCase):
    def new(self, **fields):
        return {
            "action": "structure",
            "system": "Amamake",
            "type": "Fortizar",
            "name": "Bad Fort",
            **fields,
        }

    def test_a_new_structure_is_reported(self):
        done = self.change("report_structure", **self.new(reinforce_hour=0))
        saved = EveStructure.objects.get()
        self.assertEqual(
            (saved.name, saved.reported_by, saved.reinforce_hour),
            ("Bad Fort", self.pilot, 0),
        )
        self.assertIn("reinforced at: 00:00 EVE time", done["now"])

    def test_one_the_site_has_is_not_reported_twice(self):
        known = self.structure()
        text = self.refused(
            "a value that fits", "report_structure", **self.new()
        )
        self.assertIn(f"structure_id {known.pk}", text)

    def test_one_like_it_is_offered_in_the_preview(self):
        known = self.structure()
        preview = self.preview("report_structure", **self.new(name="Other"))
        self.assertEqual(
            [s["structure_id"] for s in preview["maybe_the_same"]], [known.pk]
        )

    def test_a_hidden_structure_changes_nothing_in_the_answers(self):
        """The preview and the answer are the same with and without one."""
        answers = []
        for hidden in (False, True):
            if hidden:
                EveStructure.objects.all().delete()
                self.structure(visibility=EveStructure.VISIBILITY_PRIVATE)
            preview = self.preview("report_structure", **self.new())
            args = {**self.new(), **self.confirmed(preview)}
            data, _ = self.result("report_structure", **args)
            preview.pop("code")
            answers.append((preview, data))
        self.assertEqual(answers[0], answers[1])

    def test_a_hidden_structure_answers_like_none(self):
        hidden = self.structure(visibility=EveStructure.VISIBILITY_PRIVATE)
        self.tribe_member("pulse.fleet-commanders")
        for action, more in {
            "structure": {},
            "still_there": {},
            "condition": {"condition": "abandoned"},
            "target": {},
        }.items():
            with self.subTest(action=action):
                there, none = (
                    self.refused(
                        "the site said no",
                        "report_structure",
                        action=action,
                        structure_id=pk,
                        **more,
                    )
                    for pk in (hidden.pk, 555)
                )
                self.assertEqual(there, none)

    def test_an_update_keeps_what_is_left_out(self):
        known = self.structure(reinforce_hour=5, fitting="[Fortizar, x]")
        self.change(
            "report_structure",
            action="structure",
            structure_id=known.pk,
            name="Renamed",
        )
        known.refresh_from_db()
        self.assertEqual(
            (known.name, known.reinforce_hour, known.fitting),
            ("Renamed", 5, "[Fortizar, x]"),
        )
        kept = AgentChange.objects.get(status="saved").old
        self.assertEqual(kept["name"], "Amamake - Bad Fort")

    def test_another_fit_of_the_same_length_is_a_change(self):
        known = self.structure(fitting="[Fortizar, a]")
        self.change(
            "report_structure",
            action="structure",
            structure_id=known.pk,
            fitting="[Fortizar, b]",
        )
        known.refresh_from_db()
        self.assertEqual(known.fitting, "[Fortizar, b]")

    def test_what_eve_says_is_not_overwritten(self):
        known = self.structure(source=EveStructure.SOURCE_ESI)
        self.refused(
            "nothing to change",
            "report_structure",
            action="structure",
            structure_id=known.pk,
            name="Renamed",
        )

    def test_still_there(self):
        known = self.structure()
        self.change(
            "report_structure", action="still_there", structure_id=known.pk
        )
        known.refresh_from_db()
        self.assertEqual(known.last_confirmed_by, self.pilot)
        self.refused(
            "nothing to change",
            "report_structure",
            action="still_there",
            structure_id=known.pk,
        )

    def test_a_member_records_no_condition_and_marks_no_target(self):
        known = self.structure()
        for action, more in {
            "condition": {"condition": "abandoned"},
            "target": {"note": "Undefended"},
            "not_target": {},
        }.items():
            with self.subTest(action=action):
                self.refused(
                    "the site said no",
                    "report_structure",
                    action=action,
                    structure_id=known.pk,
                    **more,
                )

    def test_recon_records_a_condition_but_marks_no_target(self):
        self.tribe_member(INTEL_SCOUTS_CODE)
        known = self.structure()
        self.change(
            "report_structure",
            action="condition",
            structure_id=known.pk,
            condition="low_power",
        )
        known.refresh_from_db()
        self.assertEqual(known.condition, "low_power")
        self.refused(
            "the site said no",
            "report_structure",
            action="target",
            structure_id=known.pk,
        )
        self.change(
            "report_structure",
            action="condition",
            structure_id=known.pk,
            condition="nothing",
        )
        known.refresh_from_db()
        self.assertEqual(known.condition, "")

    def test_a_fleet_commander_marks_and_unmarks_a_target(self):
        self.tribe_member("pulse.fleet-commanders")
        known = self.structure()
        self.change(
            "report_structure",
            action="target",
            structure_id=known.pk,
            note="No defenders",
        )
        known.refresh_from_db()
        self.assertEqual(
            (known.is_target, known.target_note), (True, "No defenders")
        )
        # Marked again without a note, it keeps the one it has.
        self.refused(
            "nothing to change",
            "report_structure",
            action="target",
            structure_id=known.pk,
        )
        self.change(
            "report_structure", action="not_target", structure_id=known.pk
        )
        known.refresh_from_db()
        self.assertFalse(known.is_target)

    def test_moons(self):
        answer = MoonParsingResult(moons_added=1, ids_added=[1, 2])
        with mock.patch(
            "universe.router.process_moon_paste", return_value=answer
        ) as stored:
            self.preview("report_structure", action="moons", paste=MOONS)
            stored.assert_not_called()
            done = self.change("report_structure", action="moons", paste=MOONS)
        self.assertEqual(done["now"], "reported: 2 moons")
        self.refused(
            "a value that fits",
            "report_structure",
            action="moons",
            paste="Bitumens 0.5 45492",
        )

    def test_moons_nobody_stored_is_a_refusal(self):
        answer = MoonParsingResult(errors=["Moon ID 1: timed out"])
        with mock.patch(
            "universe.router.process_moon_paste", return_value=answer
        ):
            preview = self.preview(
                "report_structure", action="moons", paste=MOONS
            )
            text = self.refused(
                "the site said no",
                "report_structure",
                action="moons",
                paste=MOONS,
                **self.confirmed(preview),
            )
        self.assertIn("timed out", text)

    def test_moons_need_the_moons_right(self):
        with mock.patch(
            "agent_access.structure_tools.can_use_feature", return_value=False
        ):
            self.refused(
                "the site said no",
                "report_structure",
                action="moons",
                paste=MOONS,
            )


class ChangeTimerTest(StructureCase):
    """A Fleet Commander asks, a Fleet Commanders chief decides."""

    def setUp(self):
        super().setUp()
        self.superuser()
        self.tribe_member("pulse.fleet-commanders")
        self.timer = EveStructureTimer.objects.create(
            name="Bad Fort",
            state="armor",
            type="fortizar",
            timer=self.when,
            system_name="Amamake",
            corporation_name="Bad Corp",
            fitting="[Fortizar, Bad]",
        )

    def plan(self, **args):
        # pylint: disable-next=protected-access
        plan = structure_tools._plan_change_timer(
            self.pilot, {"timer_id": self.timer.id, **args}
        )
        self.timer.refresh_from_db()
        return plan

    def test_a_correction_keeps_what_is_left_out(self):
        plan = self.plan(
            action="correct", state="hull", time="2099-01-31 18:05"
        )
        self.assertEqual(self.timer.state, "armor")
        plan.save()
        self.assertEqual(plan.now(), plan.after)
        self.timer.refresh_from_db()
        self.assertEqual(
            (self.timer.state, f"{self.timer.timer:%Y-%m-%d %H:%M}"),
            ("hull", "2099-01-31 18:05"),
        )
        self.assertEqual(self.timer.corporation_name, "Bad Corp")
        self.assertEqual(self.timer.fitting, "[Fortizar, Bad]")

    def test_a_confirmed_timer_keeps_its_owner(self):
        plan = self.plan(action="confirm")
        self.assertEqual(plan.old["fitting"], "[Fortizar, Bad]")
        self.assertIn("fit: [Fortizar, Bad]", plan.before)
        self.assertIn("checked: no", plan.before)
        plan.save()
        self.assertIn("checked: yes", plan.now())
        self.timer.refresh_from_db()
        self.assertEqual(self.timer.corporation_name, "Bad Corp")

    def test_it_waits_for_a_fleet_commanders_chief(self):
        args = {
            "timer_id": self.timer.id,
            "action": "correct",
            "state": "hull",
        }
        preview = self.preview("change_timer", **args)
        data, result = self.result(
            "change_timer", **args, **self.confirmed(preview)
        )
        self.assertFalse(result["isError"], result)
        request = AssistantRequest.objects.get(pk=data["request"])
        self.assertEqual(request.approver_group, "pulse.fleet-commanders")
        self.timer.refresh_from_db()
        self.assertEqual(self.timer.state, "armor")

    def test_a_timer_that_isnt_there(self):
        text = self.refused(
            "the site said no",
            "change_timer",
            timer_id=self.timer.id + 99,
            action="confirm",
        )
        self.assertIn("Not found", text)

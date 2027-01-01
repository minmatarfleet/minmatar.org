"""Intel tools for assistants (#3850): sharing a paste, scouting for a
fleet, and the intel team's records."""

from unittest import mock

from django.contrib.auth.models import Permission

from agent_access.models import AgentPilotCall
from agent_access.tests.test_affiliation_tools import AffiliationCase
from agent_access.tests.test_change_tools import ChangeCase
from fleets.models import EveFleetScoutPost, EveFleetScoutRequest
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from intel.constants import INTEL_SCOUTS_CODE
from intel.models import (
    CapitalTarget,
    IntelAffiliation,
    IntelBloc,
    IntelEntity,
    IntelReport,
)

HUOLA = 30003067
SCAN = "587\tScout\tRifter\t12 km\n587\tOther\tRifter\t-\n"
FOES = 99000001


class ShareTest(ChangeCase):
    def setUp(self):
        super().setUp()
        SyncCommand().handle()
        clear_feature_cache()

    def test_a_preview_reads_the_scan_and_shares_nothing(self):
        preview = self.preview(
            "share_intel", kind="dscan", paste=SCAN, system="huola"
        )
        self.assertIn("what_it_shows", preview)
        self.assertFalse(IntelReport.objects.exists())

    def test_a_shared_scan_is_the_pilots(self):
        self.change(
            "share_intel",
            kind="dscan",
            paste=SCAN,
            system="huola",
            note="On the sun",
        )
        report = IntelReport.objects.get()
        self.assertEqual(
            (report.reporter, report.solar_system_id, report.note),
            (self.pilot, HUOLA, "On the sun"),
        )

    def test_a_paste_without_a_system_or_a_wrong_one(self):
        for more in ({}, {"system": "Nowhere"}):
            with self.subTest(more=more):
                self.refused(
                    "a value that fits",
                    "share_intel",
                    kind="dscan",
                    paste=SCAN,
                    **more,
                )

    def test_a_note_is_checked(self):
        self.refused(
            "clean text",
            "share_intel",
            kind="dscan",
            paste=SCAN,
            system="Huola",
            note="@everyone look",
        )


class ScoutingTest(ChangeCase):
    """`self.pilot` is in Recon; `self.fc` made the fleet."""

    def setUp(self):
        super().setUp()
        self.fc = self.member("fc")
        AffiliationCase.join(self.fc, "pulse.fleet-commanders")
        AffiliationCase.join(self.pilot, INTEL_SCOUTS_CODE)
        self.main_in(self.pilot, 9100, 98000001)
        SyncCommand().handle()
        clear_feature_cache()
        self.op = self.fleet(self.fc)
        self.recon, self.command = self.key, self.token(self.fc)

    def asked(self, fleet=None):
        return EveFleetScoutRequest.objects.create(
            eve_fleet=fleet or self.op,
            solar_system_id=HUOLA,
            name="Huola",
            created_by=self.fc,
        )

    def work(self, key, action, **args):
        self.key = key
        return self.change(
            "work_intel_task",
            **{"fleet_id": self.op.pk, "action": action, **args},
        )

    def test_from_the_ask_to_the_report(self):
        self.work(self.command, "ask", scout="huola")
        asked = EveFleetScoutRequest.objects.get()
        self.assertEqual(asked.solar_system_id, HUOLA)
        self.work(self.recon, "take", request_id=asked.pk)
        asked.refresh_from_db()
        self.assertEqual(asked.taken_by, self.pilot)
        done = self.work(
            self.recon,
            "report",
            request_id=asked.pk,
            nobody=True,
            note="All quiet",
        )
        self.assertIn("nobody there", done["now"])
        self.assertEqual(asked.reports.get().note, "All quiet")
        self.key = self.command
        self.refused(
            "the site said no",
            "work_intel_task",
            fleet_id=self.op.pk,
            action="take_back",
            request_id=asked.pk,
        )

    def test_counting_capitals_is_another_ask(self):
        EveFleetScoutRequest.objects.create(
            eve_fleet=self.op,
            alliance_id=99000001,
            name="Huola",
            count_capitals=True,
        )
        self.work(self.command, "ask", scout="Huola")
        self.assertTrue(
            self.op.scout_requests.filter(solar_system_id=HUOLA).exists()
        )

    def test_asking_never_pings_recon(self):
        self.work(self.command, "ask", scout="Huola")
        self.assertIsNone(EveFleetScoutPost.objects.get().ping_due_at)

    def test_hand_back_and_take_back(self):
        asked = self.asked()
        self.work(self.recon, "take", request_id=asked.pk)
        self.work(self.recon, "hand_back", request_id=asked.pk)
        self.work(self.command, "take_back", request_id=asked.pk)
        self.assertFalse(EveFleetScoutRequest.objects.exists())

    def test_after_the_fleet_a_request_can_still_be_given_up(self):
        asked = self.asked()
        self.work(self.recon, "take", request_id=asked.pk)
        self.op.status = "complete"
        self.op.save()
        self.key = self.command
        text = self.refused(
            "the site said no",
            "work_intel_task",
            fleet_id=self.op.pk,
            action="ask",
            scout="Amamake",
        )
        self.assertIn("This fleet is over", text)
        self.work(self.recon, "hand_back", request_id=asked.pk)
        self.work(self.command, "take_back", request_id=asked.pk)
        self.assertFalse(EveFleetScoutRequest.objects.exists())

    def test_a_report_says_only_what_is_saved(self):
        asked = self.asked()
        self.work(self.recon, "take", request_id=asked.pk)
        for more in (
            {"nobody": True, "system": "Jita"},
            {"paste": SCAN},
            {},
        ):
            with self.subTest(more=more):
                self.refused(
                    "a value that fits",
                    "work_intel_task",
                    fleet_id=self.op.pk,
                    action="report",
                    request_id=asked.pk,
                    note=str(len(more)),
                    **more,
                )
                AgentPilotCall.objects.all().delete()

    def test_each_side_does_its_own_part(self):
        asked = self.asked()
        for key, action, more in (
            (self.recon, "ask", {"scout": "Amamake"}),
            (self.recon, "take_back", {"request_id": asked.pk}),
            (self.command, "take", {"request_id": asked.pk}),
            (self.recon, "report", {"request_id": asked.pk, "nobody": True}),
        ):
            with self.subTest(action=action):
                self.key = key
                self.refused(
                    "the site said no",
                    "work_intel_task",
                    fleet_id=self.op.pk,
                    action=action,
                    **more,
                )

    def test_a_private_fleet_answers_like_none(self):
        secret = self.fleet(self.fc, invite_only=True)
        asked = self.asked(secret)
        for key in (self.recon, self.command):
            self.key = key
            there, none = (
                self.refused(
                    "the site said no",
                    "work_intel_task",
                    fleet_id=pk,
                    action="take",
                    request_id=asked.pk,
                )
                for pk in (secret.pk, 987654)
            )
            self.assertEqual(there, none)
            there, none = (
                self.error(key, "get_intel", section="scouting", fleet_id=pk)
                for pk in (secret.pk, 987654)
            )
            self.assertEqual(there, none)

    def test_a_member_isnt_offered_it(self):
        self.assertNotIn(
            "work_intel_task",
            self.tool_names(self.token(self.member("line"))),
        )


class RecordsTest(ChangeCase):
    """`self.pilot` is on the intel team."""

    def setUp(self):
        super().setUp()
        self.pilot.user_permissions.add(
            Permission.objects.get(codename="change_intelaffiliation")
        )
        SyncCommand().handle()
        clear_feature_cache()
        self.bloc = IntelBloc.objects.create(name="Reds", notes="Old")
        self.foe = IntelEntity.objects.create(
            kind="alliance", eve_id=FOES, name="Foes"
        )

    def link(self, status="suggested", bloc=None):
        return IntelAffiliation.objects.create(
            entity=self.foe,
            bloc=bloc or self.bloc,
            relation="pet",
            status=status,
            source="inferred",
            note="From kills",
        )

    def test_a_bloc_keeps_what_is_left_out(self):
        self.change(
            "change_intel_records",
            action="change_bloc",
            bloc_id=self.bloc.pk,
            name="Red Bloc",
        )
        self.bloc.refresh_from_db()
        self.assertEqual(
            (self.bloc.name, self.bloc.notes), ("Red Bloc", "Old")
        )

    def test_a_suggested_link_is_rejected_and_keeps_its_note(self):
        row = self.link()
        self.change(
            "change_intel_records", action="reject_link", affiliation_id=row.pk
        )
        row.refresh_from_db()
        self.assertEqual((row.status, row.note), ("rejected", "From kills"))

    def test_no_action_confirms_a_link(self):
        """It would delete the site's other guesses, so it isn't here."""
        row = self.link()
        for action in ("reject_link", "correct_link"):
            with self.subTest(action=action):
                self.refused(
                    "a value that fits",
                    "change_intel_records",
                    action=action,
                    affiliation_id=row.pk,
                    relation="ally",
                )

    def test_a_correction_never_deletes_a_guess(self):
        row = self.link("confirmed")
        guess = self.link(bloc=IntelBloc.objects.create(name="Blues"))
        args = {
            "action": "correct_link",
            "affiliation_id": row.pk,
            "relation": "ally",
        }
        self.refused("the site said no", "change_intel_records", **args)
        self.assertTrue(IntelAffiliation.objects.filter(pk=guess.pk).exists())
        guess.delete()
        self.change("change_intel_records", **args)
        row.refresh_from_db()
        self.assertEqual((row.status, row.relation), ("confirmed", "ally"))

    def test_investigate(self):
        self.change(
            "change_intel_records",
            action="investigate",
            kind="alliance",
            eve_id=FOES,
        )
        self.foe.refresh_from_db()
        self.assertEqual(self.foe.status, "queued")

    def test_the_teams_pages(self):
        row = self.link()
        review = self.data(self.key, "get_intel", section="review")
        self.assertEqual([s["id"] for s in review["suggestions"]], [row.pk])
        blocs = self.data(self.key, "get_intel", section="blocs")
        self.assertEqual([b["id"] for b in blocs["blocs"]], [self.bloc.pk])
        line = self.token(self.member("line"))
        for section in ("review", "blocs"):
            self.error(line, "get_intel", section=section)

    def test_recon_tracks_capitals_and_nothing_else(self):
        scout = self.member("scout")
        AffiliationCase.join(scout, INTEL_SCOUTS_CODE)
        SyncCommand().handle()
        clear_feature_cache()
        self.key = self.token(scout)
        with mock.patch(
            "intel.endpoints.capitals.post_target._alliance_named",
            return_value={FOES: "Foes"},
        ):
            self.change(
                "change_intel_records",
                action="track_alliance",
                alliance="foes",
            )
        self.assertTrue(CapitalTarget.objects.get().is_active)
        self.change(
            "change_intel_records", action="stop_tracking", alliance="Foes"
        )
        self.assertFalse(CapitalTarget.objects.get().is_active)
        row = self.link()
        for args in (
            {"action": "change_bloc", "bloc_id": self.bloc.pk, "name": "X"},
            {"action": "reject_link", "affiliation_id": row.pk},
            {"action": "investigate", "kind": "alliance", "eve_id": FOES},
        ):
            with self.subTest(args=args):
                self.refused(
                    "the site said no", "change_intel_records", **args
                )

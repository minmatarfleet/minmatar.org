"""Who is quiet and who is flying in a corporation the alliance health review
doesn't cover (#4103), by the Members tab's rule."""

from datetime import timedelta
from unittest import mock

from django.utils import timezone

from agent_access.tests.pilot_helpers import BUILD, FL33T
from agent_access.tests.test_corporation_tools import CORP, CorporationCase
from eveonline.models import EveAlliance, EveCharacter, EveCorporation

TOOL = "corp_activity_review"
STATS = (
    "agent_access.corp_activity.corporation_stats",
    "eveonline.endpoints.corporations.get_corp_member_details.corporation_stats",
)


class ActivityTest(CorporationCase):
    """`self.corp` is an associate corporation; `self.ceo` is asking."""

    def setUp(self):
        super().setUp()
        build, _ = EveAlliance.objects.get_or_create(
            alliance_id=BUILD, defaults={"name": "Associates"}
        )
        EveCorporation.objects.filter(corporation_id=CORP).update(
            alliance=build
        )
        self.facts = {}
        self.mining = {}
        self.stats = {
            "member_activity": {},
            "member_facts": self.facts,
            "mining_facts": self.mining,
        }
        for target in STATS:
            mock.patch(target, return_value=self.stats).start()
        self.as_user(self.ceo)

    def pilot_of(self, name, character_id, fleets=0, joined_days=400):
        user = self.member(name.lower())
        self.main_in(user, character_id, CORP)
        EveCharacter.objects.filter(character_id=character_id).update(
            character_name=name
        )
        joined = timezone.now() - timedelta(days=joined_days)
        self.facts[character_id] = {
            "person_fleets_90d": fleets,
            "corp_joined_at": joined.isoformat(),
        }
        return user

    def review(self):
        data, result = self.result(TOOL, corporation_id=CORP)
        self.assertFalse(result["isError"], result)
        return data

    def names(self, rows):
        return [row["pilot"] for row in rows]

    def focus(self, value):
        EveCorporation.objects.filter(corporation_id=CORP).update(
            activity_focus=value
        )

    def test_quiet_and_flying_by_fleets(self):
        self.pilot_of("Quiet", 9401)
        self.pilot_of("Flyer", 9402, fleets=3)
        self.pilot_of("Sometimes", 9403, fleets=1)
        data = self.review()
        self.assertIn("Quiet", self.names(data["quiet"]))
        self.assertEqual(["Flyer"], self.names(data["active"]))
        self.assertNotIn("Sometimes", self.names(data["quiet"]))

    def test_alts_are_one_person(self):
        user = self.pilot_of("Main", 9401, fleets=4)
        self.character(user, 9402, CORP)
        data = self.review()
        self.assertEqual(["Main"], self.names(data["active"]))
        self.assertNotIn("Pilot 9402", self.names(data["quiet"]))

    def test_a_newcomer_is_marked(self):
        self.pilot_of("New", 9401, joined_days=10)
        self.pilot_of("Old", 9402)
        quiet = {r["pilot"]: r for r in self.review()["quiet"]}
        self.assertTrue(quiet["New"]["new"])
        self.assertNotIn("new", quiet["Old"])

    def test_a_character_nobody_registered_is_only_counted(self):
        self.character(None, 9499, CORP)
        data = self.review()
        self.assertEqual(1, data["not_registered"])
        self.assertNotIn("Pilot 9499", self.names(data["quiet"]))

    def test_a_mining_corporation_counts_mining(self):
        self.focus("mining")
        self.pilot_of("Miner", 9401)
        self.pilot_of("Idle", 9402, fleets=5)
        self.pilot_of("Unknown", 9403)
        self.mining[9401] = {"mining_days_90d": 3, "mining_fleets_90d": 0}
        self.mining[9402] = {"mining_days_90d": 0, "mining_fleets_90d": 0}
        data = self.review()
        self.assertEqual(["Miner"], self.names(data["active"]))
        self.assertIn("Idle", self.names(data["quiet"]))
        self.assertNotIn("Unknown", self.names(data["quiet"]))

    def test_counting_both_needs_neither(self):
        self.focus("both")
        self.pilot_of("Flyer", 9401, fleets=3)
        self.pilot_of("Idle", 9402)
        for character_id in (9401, 9402):
            self.mining[character_id] = {"mining_days_90d": 0}
        data = self.review()
        self.assertEqual(["Flyer"], self.names(data["active"]))
        self.assertIn("Idle", self.names(data["quiet"]))

    def test_figures_not_worked_out_yet(self):
        self.pilot_of("Quiet", 9401)
        self.stats.clear()
        data = self.review()
        self.assertNotIn("quiet", data)
        self.assertIn("not worked out yet", data["note"])

    def test_a_covered_corporation_is_sent_to_the_review(self):
        EveCorporation.objects.filter(corporation_id=CORP).update(
            alliance=EveAlliance.objects.get(alliance_id=FL33T)
        )
        data = self.review()
        self.assertNotIn("quiet", data)
        self.assertIn("corp_trial_tasks", data["note"])

    def test_another_pilot_is_not_offered_it(self):
        user = self.pilot_of("Nobody", 9401)
        self.not_offered(user, TOOL, corporation_id=CORP)

    def test_leave_is_shown(self):
        user = self.pilot_of("Away", 9401)
        self.set_status(user, "on_leave")
        quiet = {r["pilot"]: r for r in self.review()["quiet"]}
        self.assertEqual("on_leave", quiet["Away"]["community_status"])

    def test_an_unshared_mining_ledger_is_marked(self):
        self.focus("mining")
        self.pilot_of("Hidden", 9401)
        self.pilot_of("Shared", 9402)
        self.mining[9401] = {"mining_days_90d": 0, "mining_scope": False}
        self.mining[9402] = {"mining_days_90d": 0, "mining_scope": True}
        quiet = {r["pilot"]: r for r in self.review()["quiet"]}
        self.assertTrue(quiet["Hidden"]["mining_not_shared"])
        self.assertNotIn("mining_not_shared", quiet["Shared"])

    def test_mining_not_worked_out_is_counted(self):
        self.focus("mining")
        self.pilot_of("Unknown", 9401)
        data = self.review()
        # The pilot, the CEO and the director.
        self.assertEqual(3, data["mining_unknown_count"])

    def test_a_main_elsewhere_names_the_character_here_too(self):
        user = self.pilot_of("Here", 9401)
        self.main_in(user, 9402, None)
        rows = {r["pilot"]: r for r in self.review()["quiet"]}
        row = rows["Pilot 9402"]
        self.assertEqual(
            ("Pilot 9402", "Here"), (row["pilot"], row["character"])
        )

    def test_the_trial_tool_points_here(self):
        data, _ = self.result("corp_trial_tasks", corporation_id=CORP)
        self.assertIn(TOOL, data["note"])

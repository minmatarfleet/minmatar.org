"""Recommendations on a group's page: who gets them, and deciding."""

from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from intel.models import (
    IntelGroupRead,
    IntelRecommendationDecision,
    IntelRecord,
    IntelStanding,
)
from intel.tests.test_standings_api import FOE, StandingsTestCase

HUOLA = 30003067
PATH = f"/alliance/{FOE}/recommendations"


def proof(ago, place="", **fields):
    return {
        "at": (timezone.now() - ago).isoformat(),
        "type_id": 81826,
        "type_name": "Metenox Moon Drill",
        "place": place,
        "location_id": len(place),
        "killmail_id": 7,
        "other_kind": "",
        "other_id": None,
        "other_name": "",
        **fields,
    }


def finding(key, reason, **fields):
    return {
        "key": key,
        "kind": "structure",
        "reason": reason,
        "score": 50,
        "system_id": HUOLA,
        "system_name": "Huola",
        "type_id": 81826,
        "place": "",
        "pilots": 0,
        "days": 0,
        "name": "",
        "who": "",
        "proof": [],
        **fields,
    }


class RecommendationsTestCase(StandingsTestCase):
    def setUp(self):
        super().setUp()
        IntelStanding.objects.create(entity=self.foe, standing="enemy")
        now = timezone.now()
        week = timedelta(days=7)
        self.drill = finding(
            "drill:1",
            "drill_lost",
            place="VII, moon 4",
            proof=[proof(week, "VII, moon 4")],
        )
        self.offices = finding(
            "offices:1",
            "offices_destroyed",
            type_id=2233,
            place="I",
            proof=[proof(week, "I"), proof(week, "II")],
        )
        self.staging = finding(
            "staging:1",
            "deaths",
            kind="staging",
            type_id=None,
            place="VI - Lamp Works",
            pilots=9,
            days=8,
        )
        self.read = IntelGroupRead.objects.create(
            entity=self.foe,
            tried_at=now,
            read_at=now,
            covered_from=now - timedelta(days=12, hours=1),
            fights_in=[{"system_id": HUOLA, "name": "Huola", "kills": 4}],
            findings=[self.drill, self.offices, self.staging],
        )

    def keys(self, user=None):
        page = self.page(user or self.fc)["recommendations"]
        return [item["key"] for item in page["items"]]

    def decide(self, key, verdict="confirmed", user=None):
        return self.call(
            "post", PATH, user or self.fc, {"key": key, "verdict": verdict}
        )

    def test_other_pilots_get_no_hint_but_see_where_they_fight(self):
        page = self.page(self.pilot)
        self.assertIsNone(page["recommendations"])
        self.assertEqual(page["fights_in"]["days"], 12)
        self.assertEqual(page["fights_in"]["systems"][0]["kills"], 4)
        self.assertEqual(
            self.decide("drill:1", user=self.pilot).status_code, 403
        )
        self.decide("drill:1", "rejected")
        decision = IntelRecommendationDecision.objects.get()
        undo = self.call(
            "delete", f"/recommendations/{decision.id}", self.pilot
        )
        self.assertEqual(undo.status_code, 403)

    def test_nothing_before_the_first_read(self):
        IntelGroupRead.objects.update(read_at=None, findings=[])
        page = self.page(self.fc)
        self.assertFalse(page["recommendations"]["ready"])
        self.assertIsNone(page["fights_in"])

    def test_a_group_without_a_standing_is_read_when_an_fc_opens_it(self):
        IntelStanding.objects.all().delete()
        self.assertIsNone(self.page(self.pilot)["fights_in"])
        self.assertIsNotNone(self.page(self.fc)["fights_in"])
        self.assertIn("drill:1", self.keys())
        self.read.delete()
        self.page(self.pilot)
        self.assertFalse(IntelGroupRead.objects.exists())
        self.assertFalse(self.page(self.fc)["recommendations"]["ready"])
        self.assertIsNotNone(IntelGroupRead.objects.get().wanted_at)

    def test_confirm_moves_it_to_structures_and_undo_takes_it_back(self):
        self.assertEqual(self.decide("drill:1").status_code, 200)
        page = self.page(self.fc)
        self.assertNotIn("drill:1", self.keys())
        (row,) = page["structures"]
        self.assertEqual(
            (row["place"], row["type_name"], row["audience"]),
            ("VII, moon 4", "Metenox Moon Drill", "alliance"),
        )
        (decided,) = page["recommendations"]["decided"]
        self.assertEqual(decided["verdict"], "confirmed")
        self.assertEqual(self.decide("drill:1").status_code, 409)
        self.assertEqual(IntelRecord.objects.count(), 1)

        path = f"/recommendations/{decided['id']}"
        self.assertEqual(self.call("delete", path, self.fc).status_code, 200)
        self.assertEqual(self.page(self.fc)["structures"], [])
        self.assertIn("drill:1", self.keys())
        self.assertEqual(self.call("delete", path, self.fc).status_code, 404)

    def undo(self, user=None):
        decision = IntelRecommendationDecision.objects.get()
        path = f"/recommendations/{decision.id}"
        return self.call("delete", path, user or self.fc).status_code

    def test_undo_leaves_a_hidden_record_alone_and_says_nothing(self):
        self.decide("drill:1")
        IntelRecord.objects.update(
            audience="diplomats", created_by=self.diplomat
        )
        page = self.page(self.fc)["recommendations"]
        self.assertEqual(page["decided"], [])
        self.assertEqual(self.undo(), 404)
        self.assertTrue(IntelRecord.objects.exists())

    def test_undo_keeps_what_someone_changed_since(self):
        self.decide("staging:1")
        record = IntelRecord.objects.get()
        record.place = "Dock Nine"
        record.save()
        self.assertEqual(self.undo(), 200)
        self.assertTrue(IntelRecord.objects.exists())
        self.assertNotIn("staging:1", self.keys(), "It is on the page")

    def test_undo_is_for_a_day(self):
        self.decide("drill:1", "rejected")
        IntelRecommendationDecision.objects.update(
            decided_at=timezone.now() - timedelta(hours=25)
        )
        self.assertEqual(self.undo(), 404)

    def test_a_drill_reported_without_a_name_is_that_drill(self):
        self.save(
            self.fc,
            kind="structure",
            type_id=81826,
            system_id=HUOLA,
            place="Metenox Moon Drill",
        )
        self.assertNotIn("drill:1", self.keys())

    def test_offices_without_a_planet_name_still_count(self):
        for number, row in enumerate(self.offices["proof"]):
            row.update(place="", location_id=number)
        self.read.findings = [self.offices]
        self.read.save()
        (item,) = self.page(self.fc)["recommendations"]["items"]
        self.assertEqual((item["count"], item["places"]), (2, []))

    def test_confirming_offices_saves_one_for_each_planet(self):
        self.decide("offices:1")
        places = [s["place"] for s in self.page(self.fc)["structures"]]
        self.assertEqual(sorted(places), ["I", "II"])

    def test_a_confirmed_staging_is_for_fleet_commanders(self):
        self.decide("staging:1")
        record = IntelRecord.objects.get()
        self.assertEqual(
            (record.kind, record.audience, record.place, record.purpose),
            ("staging", "fleet_commanders", "VI - Lamp Works", "other"),
        )
        self.assertEqual(self.page(self.pilot)["records"], [])

    def test_a_friends_confirmed_staging_is_for_everyone(self):
        IntelStanding.objects.update(standing="friend")
        self.decide("staging:1")
        self.assertEqual(IntelRecord.objects.get().audience, "alliance")

    def test_not_theirs_hides_it_until_new_kills_say_otherwise(self):
        for key in ("drill:1", "staging:1"):
            self.decide(key, "rejected")
        self.assertEqual(self.keys(), ["offices:1"])
        self.assertFalse(IntelRecord.objects.exists())
        IntelRecommendationDecision.objects.update(
            decided_at=timezone.now() - timedelta(days=3)
        )
        self.assertEqual(self.page(self.fc)["recommendations"]["decided"], [])
        # Before the decision, but nobody had read it by then.
        again = proof(timedelta(days=4), "VII, moon 4")
        self.drill["proof"].insert(0, again)
        self.read.findings = [self.drill, self.staging]
        self.read.save()
        (item,) = self.page(self.fc)["recommendations"]["items"]
        self.assertEqual(item["key"], "drill:1")
        self.assertEqual(len(item["proof"]), 1, "Only the new loss")

    def test_what_is_on_the_page_already_is_left_out(self):
        self.save(
            self.fc,
            kind="structure",
            type_id=2233,
            system_id=HUOLA,
            place="II",
        )
        (offices,) = [
            item
            for item in self.page(self.fc)["recommendations"]["items"]
            if item["key"] == "offices:1"
        ]
        self.assertEqual((offices["count"], offices["places"]), (1, ["I"]))
        self.save(self.fc, kind="staging", system_id=HUOLA)
        self.assertNotIn("staging:1", self.keys())

    def test_a_record_the_fc_cannot_see_changes_nothing(self):
        self.save(
            self.diplomat,
            kind="staging",
            system_id=HUOLA,
            audience="diplomats",
        )
        self.assertIn("staging:1", self.keys(self.fc))
        self.assertNotIn("staging:1", self.keys(self.diplomat))

    def test_timers_only_for_who_sees_the_timer_board(self):
        self.read.findings = [finding("timer:1", "timer_owner")]
        self.read.save()
        self.assertEqual(self.keys(self.fc), ["timer:1"])
        with patch(
            "intel.standings.recommendations.can_use_feature",
            return_value=False,
        ):
            self.assertEqual(self.keys(self.fc), [])
            self.assertEqual(self.decide("timer:1").status_code, 409)

    def join_recon(self):
        recon = self.member("recon", "intel.scouts")
        SyncCommand().handle()
        clear_feature_cache()
        return recon

    def test_recon_answers_and_takes_their_own_answer_back(self):
        recon = self.join_recon()
        self.assertIn("staging:1", self.keys(recon))
        answer = self.decide("staging:1", user=recon)
        self.assertEqual(answer.status_code, 200)
        saved = IntelRecord.objects.get()
        self.assertEqual(saved.audience, "fleet_commanders")
        self.assertEqual(self.undo(recon), 200)
        self.assertFalse(IntelRecord.objects.exists())

    def test_recon_leaves_an_fcs_answer_alone(self):
        recon = self.join_recon()
        self.decide("staging:1")
        page = self.page(recon)["recommendations"]
        self.assertEqual(page["decided"], [])
        self.assertEqual(self.undo(recon), 404)
        self.assertTrue(IntelRecord.objects.exists())

    def test_undoing_an_answer_on_new_kills_keeps_the_earlier_one(self):
        recon = self.join_recon()
        self.decide("drill:1", "rejected")
        IntelRecommendationDecision.objects.update(
            decided_at=timezone.now() - timedelta(days=3)
        )
        before = IntelRecommendationDecision.objects.values(
            "verdict", "finding", "decided_by", "decided_at"
        ).get()
        again = proof(timedelta(days=1), "VII, moon 4")
        self.drill["proof"].insert(0, again)
        self.read.findings = [self.drill]
        self.read.save()
        self.decide("drill:1", "rejected", user=recon)
        self.assertEqual(self.keys(), [])
        self.assertEqual(self.undo(recon), 200)
        after = IntelRecommendationDecision.objects.values(*before).get()
        self.assertEqual(after, before)
        (item,) = self.page(self.fc)["recommendations"]["items"]
        self.assertEqual(len(item["proof"]), 1, "Only the new loss")

    def test_an_fc_takes_back_what_recon_answered(self):
        self.decide("drill:1", "rejected", user=self.join_recon())
        self.assertEqual(self.undo(self.fc), 200)

    def test_a_group_recon_opens_is_read(self):
        IntelStanding.objects.all().delete()
        self.read.delete()
        self.page(self.join_recon())
        self.assertIsNotNone(IntelGroupRead.objects.get().wanted_at)

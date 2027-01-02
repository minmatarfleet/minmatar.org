"""Coalitions: many alliances under one standing and one set of agreements,
and the list of every agreement."""

# pylint: disable=protected-access

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from intel.affiliations import names, resolve
from intel.models import (
    IntelAffiliation,
    IntelBloc,
    IntelCoalitionMember,
    IntelEntity,
    IntelGroupKillmail,
    IntelGroupRead,
    IntelRecord,
    IntelStanding,
)
from intel.standings import coalitions, evidence, kills
from intel.standings.access import viewer_for
from intel.standings.records import RecordError, check_groups
from intel.tests.test_agreements_api import (
    NORTHLIGHT,
    NOTHING,
    OTHER,
    AgreementsTestCase,
)
from intel.tests.test_standings_api import FOE, NoEsi
from structures.models import EveStructure

THIRD, LONER = 99000072, 99000073
LEAGUE = "The Lantern League"


class CoalitionTestCase(AgreementsTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.third = IntelEntity.objects.create(
            kind="alliance", eve_id=THIRD, name="Thirds"
        )
        self.loner = IntelEntity.objects.create(
            kind="alliance", eve_id=LONER, name="Loners"
        )

    def form(self, *ids, **fields):
        return {
            "name": LEAGUE,
            "standing": "frenemy",
            "alliance_ids": list(ids) or [FOE, OTHER],
            # Read when one is changed: those ``make`` puts in it.
            "was_alliance_ids": [FOE, OTHER],
            **fields,
        }

    def make(self, *ids, user=None, **fields) -> IntelEntity:
        response = self.call(
            "post", "/coalitions", user or self.fc, self.form(*ids, **fields)
        )
        self.assertEqual(response.status_code, 200, response.content)
        return IntelEntity.objects.get(
            kind="coalition", eve_id=response.json()["id"]
        )

    def refused(self, method, path, body=None, user=None) -> str:
        response = self.call(method, path, user or self.fc, body)
        self.assertEqual(response.status_code, 400, response.content)
        return response.json()["detail"]

    def league(self, coalition, user=None) -> dict:
        response = self.call(
            "get", f"/coalition/{coalition.eve_id}", user or self.pilot
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def rows(self, user=None) -> list[dict]:
        response = self.call("get", "/agreements", user or self.pilot)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["agreements"]

    def one(self, *ids, **fields) -> dict:
        """An agreement with these alliances."""
        first, *rest = ids or [FOE]
        response = self.call(
            "post",
            f"/alliance/{first}/records",
            fields.pop("user", self.fc),
            {
                "kind": "agreement",
                "audience": "alliance",
                "we_promised": {"no_shooting": ["miners", "drills"]},
                "they_promised": {"no_warmongering": True},
                "blue": True,
                "groups": [{"kind": "alliance", "id": i} for i in rest],
                **fields,
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def found(self, q, user=None, **params) -> list[dict]:
        query = "&".join(f"{k}={v}" for k, v in {"q": q, **params}.items())
        response = self.call("get", f"/search?{query}", user or self.pilot)
        return response.json()["results"]


class MakingTests(CoalitionTestCase):
    def test_it_is_one_tile_and_its_alliances_leave_the_list(self):
        IntelStanding.objects.create(entity=self.foe, standing="enemy")
        IntelStanding.objects.create(entity=self.loner, standing="enemy")
        IntelRecord.objects.create(
            entity=self.other, kind="note", audience="alliance", text="Hi"
        )
        league = self.make(FOE, OTHER, THIRD)
        groups = {g["name"]: g for g in self.listed(self.pilot)["groups"]}
        self.assertEqual(set(groups), {LEAGUE, "Loners"})
        tile = groups[LEAGUE]
        self.assertEqual(
            (tile["kind"], tile["id"], tile["standing"], tile["logo_id"]),
            ("coalition", league.eve_id, "frenemy", FOE),
        )
        self.assertEqual(tile["alliance_count"], 3)
        self.assertEqual(
            [a["id"] for a in tile["alliances"]], [FOE, OTHER, THIRD]
        )
        self.assertEqual(groups["Loners"]["alliances"], [])

    def test_its_standing_always_counts(self):
        IntelStanding.objects.create(entity=self.foe, standing="enemy")
        league = self.make()
        page = self.page(self.pilot)
        self.assertEqual(page["standing"], "frenemy")
        self.assertEqual(
            (page["coalition"]["name"], page["coalition"]["logo_id"]),
            (LEAGUE, FOE),
        )
        [result] = self.found("foes")
        self.assertEqual(
            (result["standing"], result["coalition"]), ("frenemy", LEAGUE)
        )
        for method, path, body in (
            ("put", f"/alliance/{FOE}", {"standing": "friend"}),
            ("delete", f"/alliance/{FOE}", None),
        ):
            self.assertIn(LEAGUE, self.refused(method, path, body))
        self.assertIn(
            "Break", self.refused("delete", f"/coalition/{league.eve_id}")
        )
        self.call(
            "put",
            f"/coalition/{league.eve_id}",
            self.fc,
            {"standing": "friend"},
        )
        self.assertEqual(self.page(self.pilot)["standing"], "friend")

    def test_only_an_editor_makes_and_changes_one(self):
        recon = self.member("recon", "intel.scouts")
        league = self.make()
        path = f"/coalitions/{league.eve_id}"
        for user in (self.pilot, recon):
            for method, url, body in (
                ("post", "/coalitions", self.form(THIRD, LONER, name="B")),
                ("patch", path, self.form(THIRD, LONER)),
                ("delete", path, None),
                ("post", f"{path}/leave", {"alliance_id": FOE}),
                ("get", f"/coalitions/options?ids={FOE}", None),
            ):
                response = self.call(method, url, user, body)
                self.assertEqual(response.status_code, 403, (method, url))

    def test_what_cannot_be_saved_is_said(self):
        self.make()
        for body, problem in (
            (self.form(THIRD, name="B"), "at least two"),
            (self.form(THIRD, THIRD, name="B"), "at least two"),
            (self.form(THIRD, LONER, name="  "), "name"),
            (self.form(THIRD, LONER, name=LEAGUE.upper()), "already"),
            (self.form(THIRD, FOE, name="B"), f"Foes is in {LEAGUE}"),
            (self.form(THIRD, 99011978, name="B"), "We can't be in"),
        ):
            self.assertIn(problem, self.refused("post", "/coalitions", body))
        self.assertEqual(
            IntelEntity.objects.filter(kind="coalition").count(), 1
        )
        self.assertEqual(IntelCoalitionMember.objects.count(), 2)

    def test_a_developing_one_says_what_we_talk_about(self):
        league = self.make(standing="developing", talking_about=" docking ")
        self.assertEqual(self.page(self.pilot)["talking_about"], "docking")
        self.call(
            "patch",
            f"/coalitions/{league.eve_id}",
            self.fc,
            self.form(standing="enemy", talking_about="docking"),
        )
        self.assertEqual(self.league(league)["talking_about"], "")

    def test_search_finds_it_first_and_alliances_alone_for_its_form(self):
        self.foe.name = "Lantern Foes"
        self.foe.save()
        self.make()
        self.assertEqual(
            [r["kind"] for r in self.found("lantern")],
            ["coalition", "alliance"],
        )
        self.assertEqual(
            [r["kind"] for r in self.found("lantern", kind="alliance")],
            ["alliance"],
        )
        NoEsi.known = {"corporations": [{"id": 98000009, "name": "Lanter"}]}
        self.assertEqual(
            [r["kind"] for r in self.found("lanter", kind="alliance")],
            ["alliance"],
        )


class AgreementsMoveTests(CoalitionTestCase):
    def test_an_agreement_one_had_covers_them_all(self):
        saved = self.one(agreed_with="Kael Ordane")
        league = self.make()
        for page in (
            self.league(league),
            self.page(self.pilot, FOE),
            self.page(self.pilot, OTHER),
        ):
            [record] = page["records"]
            self.assertEqual(record["id"], saved["id"])
            self.assertEqual(
                [(g["kind"], g["logo_id"]) for g in record["groups"]],
                [("coalition", FOE)],
            )
        self.assertEqual(self.page(self.fc, LONER)["records"], [])
        [tile] = self.listed(self.pilot)["groups"]
        self.assertEqual(
            tile["we_promised"]["no_shooting"], ["drills", "miners"]
        )

    def test_one_with_a_group_outside_keeps_that_group(self):
        self.one(LONER, FOE)
        league = self.make()
        [record] = self.page(self.pilot, LONER)["records"]
        self.assertEqual(
            {g["name"] for g in record["groups"]}, {LEAGUE, "Loners"}
        )
        self.assertEqual(len(self.league(league)["records"]), 1)

    def test_an_ended_one_stays_with_its_alliance(self):
        saved = self.one()
        self.call("post", f"/records/{saved['id']}/end", self.fc)
        league = self.make()
        self.assertEqual(self.league(league)["records"], [])
        self.assertEqual(len(self.page(self.pilot)["records"]), 1)
        self.assertEqual(self.page(self.pilot, OTHER)["records"], [])

    def test_an_alliance_in_one_gets_no_agreement_of_its_own(self):
        self.make()
        for groups in ([{"kind": "alliance", "id": OTHER}], None):
            response = self.agree(groups=groups)
            self.assertEqual(response.status_code, 400)
            self.assertIn(LEAGUE, response.json()["detail"])
        self.assertFalse(IntelRecord.objects.exists())
        self.assertNotIn("agreement", self.page(self.fc)["adds"])
        self.assertIn("note", self.page(self.fc)["adds"])

    def test_it_can_be_changed_and_ended_on_the_coalition(self):
        saved = self.one()
        league = self.make()
        change = {
            "audience": "alliance",
            "we_promised": {"region_ids": [NORTHLIGHT]},
            "blue": False,
            "groups": [{"kind": "coalition", "id": league.eve_id}],
        }
        path = f"/records/{saved['id']}"
        response = self.call("patch", path, self.fc, change)
        self.assertEqual(response.status_code, 200, response.content)
        # A form that was open since before the coalition was made.
        stale = {**change, "groups": [{"kind": "alliance", "id": FOE}]}
        self.assertIn(LEAGUE, self.refused("patch", path, stale))
        self.assertEqual(
            self.call("post", f"{path}/end", self.fc).status_code, 200
        )
        self.assertEqual(
            IntelRecord.objects.get(pk=saved["id"]).entity, league
        )

    def test_nobody_learns_that_a_hidden_one_moved(self):
        self.one(user=self.diplomat, audience="strategic")
        path = f"/coalitions/options?ids={FOE},{OTHER}"
        offer = self.call("get", path, self.fc).json()
        self.assertEqual(offer["agreements"], [])
        seen = self.call("get", path, self.diplomat).json()
        self.assertEqual(seen["agreements"], ["Foes"])
        league = self.make()
        for user in (self.pilot, self.fc):
            self.assertEqual(self.rows(user), [])
            for page in (self.league(league, user), self.page(user, OTHER)):
                self.assertEqual(page["records"], [])
                self.assertIsNone(page["blue_warning"])
            [tile] = self.listed(user)["groups"]
            self.assertEqual(tile["we_promised"], NOTHING)
        self.assertEqual(len(self.league(league, self.diplomat)["records"]), 1)


class LeavingTests(CoalitionTestCase):
    def leave(self, league, eve_id):
        path = f"/coalitions/{league.eve_id}/leave"
        return self.call("post", path, self.fc, {"alliance_id": eve_id})

    def test_who_leaves_has_no_standing_and_no_agreement(self):
        IntelStanding.objects.create(entity=self.foe, standing="enemy")
        IntelGroupRead.objects.create(entity=self.foe, read_at=timezone.now())
        self.one()
        league = self.make(FOE, OTHER, THIRD)
        self.assertEqual(self.leave(league, FOE).status_code, 200)
        page = self.page(self.pilot)
        self.assertEqual(
            (page["standing"], page["coalition"], page["records"]),
            (None, None, []),
        )
        # The next one's logo is the coalition's now.
        self.assertEqual(self.league(league)["logo_id"], OTHER)
        # What we read of its kills isn't thrown away at once.
        kills._forget()
        self.assertTrue(IntelGroupRead.objects.exists())

    def test_the_last_two_cannot_be_split_by_leaving(self):
        league = self.make()
        response = self.leave(league, FOE)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Break it up", response.json()["detail"])
        self.assertEqual(self.leave(league, LONER).status_code, 200)
        self.assertEqual(IntelCoalitionMember.objects.count(), 2)

    def test_the_form_adds_removes_and_orders(self):
        self.one(THIRD)
        league = self.make()
        response = self.call(
            "patch",
            f"/coalitions/{league.eve_id}",
            self.fc,
            self.form(THIRD, OTHER, name="New name"),
        )
        self.assertEqual(response.status_code, 200, response.content)
        page = self.league(league)
        self.assertEqual(page["name"], "New name")
        self.assertEqual([a["id"] for a in page["alliances"]], [THIRD, OTHER])
        self.assertEqual(len(page["records"]), 1)
        self.assertIsNone(self.page(self.pilot)["standing"])

    def test_a_form_opened_before_someone_elses_change_is_refused(self):
        self.one(THIRD)
        league = self.make()
        path = f"/coalitions/{league.eve_id}"
        self.call("patch", path, self.fc, self.form(FOE, OTHER, THIRD))
        self.assertIn(
            "Someone else changed this",
            self.refused("patch", path, self.form(name="Renamed")),
        )
        page = self.league(league)
        self.assertEqual(page["name"], LEAGUE)
        self.assertEqual(len(page["alliances"]), 3)
        self.assertEqual(len(page["records"]), 1)

    def test_saving_on_one_just_broken_up_is_refused(self):
        league = self.make()
        gone = IntelEntity.objects.get(pk=league.pk)
        self.call("delete", f"/coalitions/{league.eve_id}", self.fc)
        records = "intel.endpoints.standings.post_record.entity_for"
        standing = "intel.endpoints.standings.put_standing.entity_for"
        path = f"/coalition/{league.eve_id}"
        with patch(records, return_value=gone):
            detail = self.refused(
                "post",
                f"{path}/records",
                {"kind": "note", "audience": "alliance", "text": "Late"},
            )
        self.assertIn("Someone else changed this", detail)
        with patch(standing, return_value=gone):
            response = self.call("put", path, self.fc, {"standing": "friend"})
        self.assertEqual(response.status_code, 404)

    def test_an_agreement_saved_meanwhile_stays_as_it_was_saved(self):
        """Read before it is held, the alliance would still be in it."""
        made = self.one(FOE, LONER)
        record = IntelRecord.objects.get(pk=made["id"])
        held = coalitions.groups_in

        def edited(found):
            record.parties.clear()
            IntelRecord.objects.filter(pk=record.pk).update(entity=self.loner)
            fresh = IntelRecord.objects.get(pk=found.pk)
            return held(fresh)

        with patch.object(coalitions, "groups_in", side_effect=edited):
            self.make()
        record.refresh_from_db()
        self.assertEqual(record.entity, self.loner)
        self.assertEqual(record.parties.count(), 0)

    def test_the_log_says_where_an_agreement_came_from(self):
        made = self.one(THIRD)
        with self.assertLogs("intel.standings.coalitions", "INFO") as logs:
            league = self.make(FOE, THIRD)
        self.assertIn(
            f"Agreement {made['id']} of [{self.third.pk}] moved to "
            f"coalition {league.pk}",
            logs.output[0],
        )

    def test_more_agreements_ask_no_more_of_the_database(self):
        league = self.make()
        paths = ("/agreements", f"/coalition/{league.eve_id}")

        def queries() -> list[int]:
            counts = []
            for path in paths:
                with CaptureQueriesContext(connection) as found:
                    self.call("get", path, self.pilot)
                counts.append(len(found))
            return counts

        def agree():
            record = IntelRecord.objects.create(
                entity=league,
                kind="agreement",
                audience="alliance",
                we_promised={
                    "no_shooting": ["miners"],
                    "regions": [],
                    "no_warmongering": False,
                },
            )
            record.parties.add(self.loner)

        agree()
        queries()
        few = queries()
        for _ in range(4):
            agree()
        self.assertEqual(queries(), few)

    def test_names_we_do_not_have_are_asked_in_one_call(self):
        known = {99000081: "alliance Far", 99000082: "alliance Near"}
        with patch.object(names, "_esi_groups", return_value=known) as asked:
            self.make(*known)
        self.assertEqual(asked.call_count, 1)

    def test_broken_up_its_agreement_goes_on_with_each(self):
        IntelStanding.objects.create(entity=self.foe, standing="enemy")
        self.one(FOE, LONER)
        league = self.make(FOE, OTHER, THIRD)
        note = IntelRecord.objects.create(
            entity=league, kind="note", audience="alliance", text="Kept"
        )
        gone = IntelRecord.objects.create(
            entity=league, kind="note", audience="alliance", text="Removed"
        )
        gone.delete()
        response = self.call("delete", f"/coalitions/{league.eve_id}", self.fc)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(IntelEntity.objects.filter(kind="coalition").exists())
        for eve_id in (FOE, OTHER, THIRD, LONER):
            page = self.page(self.pilot, eve_id)
            self.assertIsNone(page["standing"])
            [record] = [r for r in page["records"] if r["kind"] == "agreement"]
            self.assertEqual(
                {g["id"] for g in record["groups"]},
                {FOE, OTHER, THIRD, LONER},
            )
        note.refresh_from_db()
        self.assertEqual(note.entity, self.foe)
        self.assertEqual(
            IntelRecord.all_objects.get(pk=gone.pk).entity, self.foe
        )


class AgreementsListTests(CoalitionTestCase):
    def test_every_one_the_pilot_may_see_soonest_end_first(self):
        soon = (self.today + timedelta(days=4)).isoformat()
        later = (self.today + timedelta(days=9)).isoformat()
        self.one(LONER)
        self.one(THIRD, until=later)
        self.one(OTHER, until=soon)
        self.one(FOE, until=soon, user=self.diplomat, audience="strategic")
        ended = self.one(FOE)
        self.call("post", f"/records/{ended['id']}/end", self.fc)
        self.assertEqual(
            [(r["groups"][0]["name"], r["until"]) for r in self.rows()],
            [("Others", soon), ("Thirds", later), ("Loners", None)],
        )
        self.assertEqual(len(self.rows(self.diplomat)), 4)
        self.assertEqual(
            self.rows()[0]["they_promised"],
            {**NOTHING, "no_warmongering": True},
        )

    def test_outside_the_alliance_nobody_reads_it(self):
        stranger = User.objects.create(username="stranger")
        self.assertEqual(
            self.call("get", "/agreements", stranger).status_code, 403
        )

    def test_a_coalition_is_one_row(self):
        self.one()
        self.make()
        [row] = self.rows()
        self.assertEqual(
            [(g["name"], g["logo_id"]) for g in row["groups"]], [(LEAGUE, FOE)]
        )


class PageTests(CoalitionTestCase):
    def test_structures_and_stagings_are_everybodys(self):
        EveStructure.objects.create(
            id=-1,
            system_id=1,
            system_name="Amamake",
            type_id=35832,
            type_name="Astrahus",
            name="Home",
            owner_alliance_name="Others",
            source=EveStructure.SOURCE_REPORTED,
            visibility="alliance",
            reported_at=timezone.now(),
        )
        for entity, kind, audience, place in (
            (self.foe, "structure", "alliance", "A"),
            (self.foe, "structure", "diplomats", "B"),
            (self.third, "staging", "alliance", "C"),
            (self.third, "note", "alliance", "D"),
        ):
            IntelRecord.objects.create(
                entity=entity,
                kind=kind,
                audience=audience,
                place=place,
                system_name="Huola",
                solar_system_id=2,
                type_id=35833,
                text="x",
            )
        league = self.make(FOE, OTHER, THIRD)
        page = self.league(league)
        self.assertEqual(
            {(s["place"], s["owner"]) for s in page["structures"]},
            {("Home", "Others"), ("A", "Foes")},
        )
        self.assertEqual(
            {(r["kind"], r["about"]) for r in page["records"]},
            {("structure", "Foes"), ("staging", "Thirds")},
        )
        [tile] = self.listed(self.pilot)["groups"]
        self.assertEqual(tile["structures"], 2)
        self.assertEqual(tile["stagings"], ["Huola"])
        self.assertIsNone(self.league(league, self.fc)["recommendations"])

    def test_a_shared_kill_counts_once(self):
        league = self.make(FOE, OTHER, THIRD)
        now = timezone.now()
        for entity, days in ((self.foe, 30), (self.other, 5)):
            IntelGroupRead.objects.create(
                entity=entity,
                read_at=now,
                covered_from=now - timedelta(days=days),
            )
            for number, age in ((1, 1), (2, 2), (3, 20)):
                IntelGroupKillmail.objects.create(
                    entity=entity,
                    killmail_id=number,
                    lost=False,
                    killed_at=now - timedelta(days=age),
                    solar_system_id=30002537,
                    victim_type_id=587,
                )
        fights = self.league(league)["fights_in"]
        self.assertEqual(fights["days"], 5)
        self.assertEqual([s["kills"] for s in fights["systems"]], [2])

    def test_it_is_never_read_or_queued_and_its_alliances_are(self):
        league = self.make()
        self.league(league, self.fc)
        league.refresh_from_db()
        self.assertEqual(league.status, IntelEntity.Status.NEW)
        self.assertEqual(set(kills.due_groups()), {self.foe, self.other})
        response = self.call(
            "post", f"/coalition/{league.eve_id}/read", self.fc
        )
        self.assertEqual(response.status_code, 404)

    def test_alliances_staging_together_are_not_a_busy_place(self):
        mates = [self.foe, self.other, self.third, self.loner]
        for entity in mates:
            for number in range(evidence.BUSY_LOSSES):
                IntelGroupKillmail.objects.create(
                    entity=entity,
                    killmail_id=number,
                    lost=True,
                    killed_at=timezone.now(),
                    solar_system_id=1,
                    location_id=7,
                    victim_type_id=587,
                )
        self.assertEqual(evidence._busy(self.foe, {7}), {7})
        self.make(*[e.eve_id for e in mates])
        self.assertEqual(evidence._busy(self.foe, {7}), set())

    def test_the_blue_warning_names_who_differs(self):
        saved = self.one()
        league = self.make(FOE, OTHER, THIRD)
        self.contacts(alliance_99000001=5.0, alliance_99000071=-5.0)
        warning = self.league(league, self.fc)["blue_warning"]
        self.assertEqual(
            (warning["state"], warning["alliances"]),
            ("not_blue", ["Others", "Thirds"]),
        )
        self.assertIsNone(self.warning())
        self.assertEqual(
            self.page(self.fc, THIRD)["blue_warning"]["state"], "not_blue"
        )
        self.call("post", f"/records/{saved['id']}/end", self.fc)
        warning = self.league(league, self.fc)["blue_warning"]
        self.assertEqual(
            (warning["state"], warning["alliances"]), ("still_blue", ["Foes"])
        )

    def test_a_record_form_offers_only_free_partners(self):
        bloc = IntelBloc.objects.create(name="Foes", anchor=self.foe)
        corporation = IntelEntity.objects.create(
            kind="corporation", eve_id=98000001, name="Corp"
        )
        for entity, share in (
            (self.other, 0.4),
            (self.third, 0.7),
            (self.loner, 0.5),
            (corporation, 0.9),
        ):
            IntelAffiliation.objects.create(
                entity=entity,
                bloc=bloc,
                relation="ally",
                status="suggested",
                source="killmails",
                confidence=0.5,
                evidence={"share": share},
            )
        resolve.invalidate()
        self.make(LONER, 99000080, name="B")
        offer = self.call("get", f"/coalitions/options?ids={FOE}", self.fc)
        self.assertEqual(
            offer.json(),
            {
                "flies_with": "Foes",
                "offered": [
                    {"id": THIRD, "name": "Thirds", "share": 0.7},
                    {"id": OTHER, "name": "Others", "share": 0.4},
                ],
                "agreements": [],
            },
        )


class TogetherTests(CoalitionTestCase):
    def test_who_joins_while_an_agreement_is_saved(self):
        """The check runs again under the lock that joining takes."""
        self.make()
        with self.assertRaises(RecordError):
            check_groups([self.foe])

    def test_a_coalition_gone_while_its_form_was_open(self):
        league = self.make()
        with patch.object(
            coalitions, "alliances_in", side_effect=[[self.foe], []]
        ):
            with self.assertRaises(coalitions.CoalitionError):
                coalitions.break_up(league)
        self.assertTrue(viewer_for(self.fc).can_edit)

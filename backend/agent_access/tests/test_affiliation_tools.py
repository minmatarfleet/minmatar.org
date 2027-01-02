"""Affiliations for assistants (#3850): the site's own answers and changes,
and no hint of a record the pilot can't see."""

import json
from unittest import mock

from django.utils import timezone
from eveuniverse.models import (
    EveConstellation,
    EveRegion,
    EveSolarSystem,
)

from agent_access import affiliation_tools, pilot
from agent_access.models import AgentChange
from agent_access.tests.test_change_tools import ChangeCase
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from intel.affiliations import resolve
from intel.models import (
    IntelAffiliation,
    IntelBloc,
    IntelEntity,
    IntelGroupRead,
    IntelRecord,
    IntelStanding,
)
from intel.standings import groups
from intel.tests.test_standings_api import FOE, PET, NoEsi
from manage_hub.models import AssistantRequest
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

FORTIZAR = 35833
GROUP = {"kind": "alliance", "eve_id": FOE}
SECRET = "Their director answers to nobody"


class AffiliationCase(ChangeCase):
    """`self.pilot` is a Fleet Commander."""

    def setUp(self):
        super().setUp()
        self.join(self.pilot, "pulse.fleet-commanders")
        self.line = self.member("line")
        self.diplomat = self.member("dip")
        self.join(self.diplomat, "support.diplomacy")
        SyncCommand().handle()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        resolve.invalidate()
        self.addCleanup(resolve.invalidate)
        NoEsi.known = {}
        for target in (
            "intel.standings.groups.EsiClient",
            "intel.standings.records.EsiClient",
        ):
            patcher = mock.patch(target, NoEsi)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(
            groups, "group_name", side_effect=lambda kind, i: f"Group {i}"
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.foe = IntelEntity.objects.create(
            kind="alliance", eve_id=FOE, name="Foes", sightings=5
        )

    @staticmethod
    def join(user, code):
        group = TribeGroup.objects.filter(code=code).first()
        if group is None:
            tribe = Tribe.objects.create(name=code, slug=code[-20:])
            group = TribeGroup.objects.create(
                tribe=tribe, name=code, code=code
            )
        TribeGroupMembership.objects.create(
            user=user,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

    def record(self, audience="alliance", kind="note", **fields):
        return IntelRecord.objects.create(
            entity=self.foe, kind=kind, audience=audience, **fields
        )

    def standing(self, standing="enemy", **fields):
        return IntelStanding.objects.create(
            entity=self.foe, standing=standing, **fields
        )

    def group(self, user):
        return self.data(
            self.token(user), "get_affiliations", section="group", **GROUP
        )


class ReadingTest(AffiliationCase):
    def test_each_pilot_reads_the_records_the_site_shows_them(self):
        self.standing()
        for audience in ("alliance", "fleet_commanders", "diplomats"):
            self.record(audience, text=audience)

        def seen(user):
            return {
                r["text"]["written_by_a_person"]
                for r in self.group(user)["records"]
            }

        self.assertEqual(seen(self.line), {"alliance"})
        self.assertEqual(seen(self.pilot), {"alliance", "fleet_commanders"})
        self.assertEqual(
            seen(self.diplomat), {"alliance", "fleet_commanders", "diplomats"}
        )

    def test_nothing_hints_at_what_a_pilot_cannot_see(self):
        self.standing()
        self.record("diplomats", text=SECRET)
        self.record(
            "fleet_commanders",
            "staging",
            system_name="Amamake",
            purpose="main",
        )
        key = self.token(self.line)
        before = json.dumps(self.data(key, "get_affiliations"))
        page = self.group(self.line)
        IntelRecord.objects.all().delete()
        self.assertEqual(
            before, json.dumps(self.data(key, "get_affiliations"))
        )
        self.assertEqual(page, self.group(self.line))
        self.assertIsNone(page["recommendations"])
        self.assertIsNone(page["blue_warning"])

    def test_looking_saves_and_queues_nothing(self):
        """An assistant may open every group there is in a minute."""
        self.group(self.pilot)
        self.foe.refresh_from_db()
        self.assertNotEqual(self.foe.status, IntelEntity.Status.QUEUED)
        self.assertFalse(IntelGroupRead.objects.exists())
        self.data(
            self.key,
            "get_affiliations",
            section="group",
            kind="alliance",
            eve_id=PET,
        )
        self.assertFalse(IntelEntity.objects.filter(eve_id=PET).exists())

    def test_search_finds_a_group_and_its_standing(self):
        self.standing()
        data = self.data(
            self.key, "get_affiliations", section="search", search="foe"
        )
        self.assertEqual(
            data["results"],
            [
                {
                    "kind": "alliance",
                    "id": FOE,
                    "name": "Foes",
                    "logo_id": None,
                    "standing": "enemy",
                    "coalition": "",
                }
            ],
        )

    def test_what_people_typed_is_marked(self):
        self.standing("developing", talking_about="A border")
        self.record(kind="contact", character_name="Them", role="Leads")
        page = self.group(self.line)
        self.assertEqual(
            page["talking_about"], {"written_by_a_person": "A border"}
        )
        self.assertEqual(
            page["records"][0]["role"], {"written_by_a_person": "Leads"}
        )


class WhoChangesTest(AffiliationCase):
    def as_recon(self):
        """The calls after this are a Recon pilot's."""
        self.pilot = self.member("recon")
        self.join(self.pilot, "intel.scouts")
        SyncCommand().handle()
        clear_feature_cache()
        self.key = self.token(self.pilot)

    def refused(self, tool, **args):
        result = self.result(tool, **GROUP, **args)[1]
        self.assertTrue(result["isError"], (tool, args))
        return json.dumps(result)

    def test_recon_saves_what_they_find(self):
        self.as_recon()
        self.change(
            "save_group_record",
            action="add",
            record="note",
            audience="fleet_commanders",
            text="They form at 19:00",
            **GROUP,
        )
        saved = IntelRecord.objects.get()
        self.assertEqual(saved.created_by, self.pilot)
        self.change(
            "save_group_record",
            action="change",
            record_id=saved.pk,
            text="They form at 20:00",
            **GROUP,
        )
        IntelGroupRead.objects.create(
            entity=self.foe,
            tried_at=timezone.now(),
            read_at=timezone.now(),
            findings=[],
        )
        self.assertEqual(
            self.group(self.pilot)["recommendations"]["items"], []
        )

    def test_recon_is_refused_the_rest_at_the_preview(self):
        """As on the site: a preview would already say what is saved."""
        self.standing()
        pact = self.record(kind="agreement")
        note = self.record("fleet_commanders", text="Theirs")
        self.as_recon()
        names = self.tool_names(self.key)
        self.assertIn("change_standing", names)
        self.assertIn("save_group_record", names)
        self.assertNotIn("set_main_alliance", names)
        add = {"action": "add", "audience": "alliance"}
        for tool, args in (
            (
                "change_standing",
                {"action": "set_standing", "standing": "friend"},
            ),
            (
                "change_standing",
                {"action": "reject_flies_with", "affiliation_id": 1},
            ),
            (
                "save_group_record",
                {**add, "record": "contact", "pilot": "Them"},
            ),
            (
                "save_group_record",
                {**add, "record": "agreement", "we_promise": "drills"},
            ),
            (
                "save_group_record",
                {"action": "end_agreement", "record_id": pact.pk},
            ),
            (
                "save_group_record",
                {"action": "change", "record_id": note.pk, "text": "x"},
            ),
        ):
            self.assertIn(
                "Only Fleet Commanders and Diplomats",
                self.refused(tool, **args),
            )
        self.refused(
            "save_group_record",
            action="add",
            audience="diplomats",
            record="note",
            text="x",
        )
        note.refresh_from_db()
        self.assertEqual(note.text, "Theirs")

    def test_only_editors_are_offered_the_changes(self):
        tools = {"change_standing", "save_group_record"}
        for editor in (self.pilot, self.diplomat):
            self.assertLessEqual(
                tools, set(self.tool_names(self.token(editor)))
            )
        offered = self.tool_names(self.token(self.line))
        self.assertTrue(tools.isdisjoint(offered))
        self.assertIn("get_affiliations", offered)


class StandingTest(AffiliationCase):
    def stand(self, action, **args):
        return self.change("change_standing", action=action, **GROUP, **args)

    def test_setting_a_standing(self):
        done = self.stand("set_standing", standing="enemy")
        self.assertEqual(done["before"], "not on the list")
        saved = IntelStanding.objects.get()
        self.assertEqual(saved.standing, "enemy")
        self.assertEqual(saved.set_by, self.pilot)

    def test_a_developing_group_keeps_its_line_unless_told(self):
        self.standing("developing", talking_about="A border")
        self.refused(
            "nothing to change",
            "change_standing",
            action="set_standing",
            standing="developing",
            **GROUP,
        )
        self.stand(
            "set_standing", standing="developing", talking_about="A pact"
        )
        self.assertEqual(IntelStanding.objects.get().talking_about, "A pact")
        done = self.stand("set_standing", standing="friend")
        self.assertEqual(done["now"], "friend")

    def test_a_line_only_goes_with_developing(self):
        self.refused(
            "a value that fits",
            "change_standing",
            action="set_standing",
            standing="enemy",
            talking_about="A pact",
            **GROUP,
        )

    def likely(self):
        bloc = IntelBloc.objects.create(name="Foes", anchor=self.foe)
        pet = IntelEntity.objects.create(
            kind="alliance", eve_id=PET, name="Pets"
        )
        return IntelAffiliation.objects.create(
            entity=pet, bloc=bloc, relation="pet", status="suggested"
        )

    def test_what_needs_approval_is_not_offered(self):
        """Both delete the site's other guesses about the group."""
        tool = pilot.ALL_TOOLS["change_standing"].definition
        actions = tool["inputSchema"]["properties"]["action"]["enum"]
        self.assertNotIn("confirm_flies_with", actions)
        self.assertNotIn("set_main_alliance", actions)

    def test_rejecting_who_flies_with_them(self):
        row = self.likely()
        self.stand("reject_flies_with", affiliation_id=row.pk)
        row.refresh_from_db()
        self.assertEqual(row.status, "rejected")
        self.refused(
            "a value that fits",
            "change_standing",
            action="reject_flies_with",
            affiliation_id=row.pk,
            **GROUP,
        )

    def finding(self):
        IntelGroupRead.objects.create(
            entity=self.foe,
            findings=[
                {
                    "key": "deaths:1",
                    "kind": "staging",
                    "reason": "deaths",
                    "type_id": None,
                    "system_id": 30002537,
                    "system_name": "Amamake",
                    "place": "Their station",
                    "pilots": 6,
                    "days": 5,
                    "name": "",
                    "who": "",
                    "proof": [],
                }
            ],
        )

    def test_confirming_a_recommendation_saves_it(self):
        self.finding()
        preview = self.preview(
            "change_standing",
            action="confirm_recommendation",
            recommendation="deaths:1",
            **GROUP,
        )
        self.assertEqual(
            preview["after"],
            "theirs: 1 saved, seen by " "Fleet Commanders and Recon",
        )
        self.stand("confirm_recommendation", recommendation="deaths:1")
        saved = IntelRecord.objects.get()
        self.assertEqual(saved.kind, "staging")
        self.assertEqual(saved.audience, "fleet_commanders")

    def test_a_recommendation_isnt_saved_for_more_than_was_previewed(self):
        """A friend's staging is for everyone, and it became one since."""
        self.finding()
        args = {
            "action": "confirm_recommendation",
            "recommendation": "deaths:1",
            **GROUP,
        }
        preview = self.preview("change_standing", **args)
        self.standing("friend")
        self.refused(
            "know the current value",
            "change_standing",
            **args,
            **self.confirmed(preview),
        )
        self.assertFalse(IntelRecord.objects.exists())

    def test_saying_a_recommendation_is_not_theirs(self):
        self.finding()
        done = self.stand("reject_recommendation", recommendation="deaths:1")
        self.assertEqual(done["now"], "not theirs")
        self.assertFalse(IntelRecord.objects.exists())
        self.refused(
            "a value that fits",
            "change_standing",
            action="confirm_recommendation",
            recommendation="deaths:1",
            **GROUP,
        )


class RecordTest(AffiliationCase):
    def add(self, record, audience="fleet_commanders", **args):
        return self.change(
            "save_group_record",
            action="add",
            record=record,
            audience=audience,
            **GROUP,
            **args,
        )

    def wrong(self, rule, action="add", **args):
        return self.refused(
            rule, "save_group_record", action=action, **{**GROUP, **args}
        )

    def test_each_kind_saves_as_its_preview_said(self):
        NoEsi.known = {"characters": [{"id": 5, "name": "Their Pilot"}]}
        self.add("structure", system="amamake", structure="fortizar")
        self.add("staging", system="Amamake", place="Top station")
        self.add("ship_cache", system="Amamake", ships="3 Rifter\nWolf")
        self.add("note", text="They wake up\n\nlate.")
        self.add("contact", pilot="their pilot", role="Leads")
        EveRegion.objects.create(id=10009901, name="Heimatar")
        self.add(
            "agreement",
            audience="members",
            we_promise="XL structures, no warmongering, heimatar",
            they_promise="everything",
            blue=True,
            text="We stay out",
            until="2100-01-31",
            groups=f"alliance {PET}",
        )
        kinds = set(IntelRecord.objects.values_list("kind", flat=True))
        self.assertEqual(len(kinds), 6)
        self.assertEqual(
            set(IntelRecord.objects.values_list("created_by", flat=True)),
            {self.pilot.pk},
        )
        pact = IntelRecord.objects.get(kind="agreement")
        self.assertEqual(pact.parties.get().eve_id, PET)
        self.assertEqual(
            pact.we_promised,
            {
                "no_shooting": ["xl_structures"],
                "regions": [{"id": 10009901, "name": "Heimatar"}],
                "no_warmongering": True,
            },
        )
        self.assertEqual(pact.they_promised["no_shooting"], ["everything"])
        self.assertEqual(
            IntelRecord.objects.get(kind="structure").type_id, FORTIZAR
        )

    def test_a_system_that_is_not_on_the_map(self):
        region = EveRegion.objects.create(id=1, name="Far")
        far = EveConstellation.objects.create(
            id=1, name="Far", eve_region=region
        )
        EveSolarSystem.objects.create(
            id=31999999,
            name="J999999",
            eve_constellation=far,
            security_status=-1,
        )
        self.add("staging", system="j999999")
        saved = IntelRecord.objects.get()
        self.assertEqual(saved.system_name, "J999999")

    def test_groups_with_one_name_are_told_apart(self):
        with mock.patch.object(groups, "group_name", return_value="Twins"):
            done = self.add(
                "agreement",
                audience="members",
                we_promise="drills",
                blue=False,
                text="We stay out",
                groups=f"alliance {PET}, corporation {PET}",
            )
        self.assertIn(f"Twins (alliance {PET})", done["now"])
        self.assertIn(f"Twins (corporation {PET})", done["now"])

    def test_changing_one_side_keeps_the_other(self):
        EveRegion.objects.create(id=10009901, name="Heimatar")
        self.add(
            "agreement",
            audience="members",
            we_promise="Heimatar",
            they_promise="drills, miners",
            blue=False,
        )
        pact = IntelRecord.objects.get()
        change = {"action": "change", "record_id": pact.pk, **GROUP}
        done = self.change(
            "save_group_record", they_promise="no warmongering", **change
        )
        self.assertIn("stay out of fights in Heimatar", done["now"])
        self.assertIn("they promise: no warmongering", done["now"])
        pact.refresh_from_db()
        self.assertEqual(pact.we_promised["regions"][0]["name"], "Heimatar")
        self.assertEqual(pact.they_promised["no_shooting"], [])
        self.assertIn(
            "more pilots than now",
            self.wrong("a value that fits", audience="alliance", **change),
        )
        # Fewer pilots is fine, and its writer still sees it.
        self.change("save_group_record", audience="strategic", **change)
        pact.refresh_from_db()
        self.assertEqual(pact.audience, "strategic")

    def test_a_promise_that_is_not_one(self):
        pact = {"record": "agreement", "blue": False, "audience": "alliance"}
        fits = "a value that fits"
        self.assertIn(
            "Nowhere isn't something to promise",
            self.wrong(fits, **pact, we_promise="drills, Nowhere"),
        )
        self.assertIn(
            "Tick what each side promised",
            self.wrong("the site said no", **pact, we_promise="none"),
        )
        self.assertIn(
            "Pick who can see the agreement",
            self.wrong(
                "the site said no",
                **{**pact, "audience": "diplomats"},
                we_promise="drills",
            ),
        )

    def test_line_breaks_are_part_of_a_text(self):
        record = self.record("alliance", text="One two")
        self.change(
            "save_group_record",
            action="change",
            record_id=record.pk,
            text="One\ntwo",
            **GROUP,
        )
        record.refresh_from_db()
        self.assertEqual(record.text, "One\ntwo")

    def test_saving_for_others_says_the_pilot_loses_it(self):
        record = self.record("alliance", text="Loud")
        done = self.change(
            "save_group_record",
            action="change",
            record_id=record.pk,
            audience="diplomats",
            **GROUP,
        )
        self.assertIn("doesn't see it any more", done["now"])
        record.refresh_from_db()
        self.assertEqual(record.audience, "diplomats")

    def test_a_saved_value_the_form_cannot_take_is_refused(self):
        record = self.record(
            "alliance",
            "agreement",
            we_promised={
                "no_shooting": ["legacy"],
                "regions": [],
                "no_warmongering": False,
            },
        )
        self.wrong(
            "a value that fits",
            action="change",
            record_id=record.pk,
            text="New",
        )

    def test_the_same_thing_is_not_saved_twice(self):
        self.add("note", text="They wake up late.")
        self.wrong(
            "nothing to change",
            record="note",
            audience="fleet_commanders",
            text="They wake up late.",
        )

    def test_a_duplicate_the_pilot_cannot_see_is_not_told(self):
        """Diplomats saved the same note: this one is saved as if new."""
        self.record("diplomats", text="Secret", created_by=self.diplomat)
        self.add("note", audience="diplomats", text="Secret")
        self.assertEqual(IntelRecord.objects.count(), 2)

    def test_what_the_site_refuses_is_refused_in_the_preview(self):
        base = {"record": "agreement", "audience": "alliance"}
        self.assertIn(
            "Say if we set each other blue",
            self.wrong(
                "the site said no",
                **base,
                we_promise="drills",
                text="We stay out",
            ),
        )
        self.assertFalse(AgentChange.objects.exists())

    def test_values_that_do_not_fit(self):
        note = {"record": "note", "audience": "alliance", "text": "Hi there"}
        place = {"record": "staging", "audience": "alliance"}
        fits = "a value that fits"
        self.assertIn("It takes text", self.wrong(fits, **note, system="Rens"))
        self.wrong(fits, **place, system="Nowhere Real")
        pact = {
            "record": "agreement",
            "audience": "alliance",
            "we_promise": "drills",
            "text": "We stay out",
            "blue": False,
        }
        self.wrong(fits, **pact, until="soon")
        self.wrong(fits, **pact, groups="them")
        self.wrong(fits, action="change", text="No id")

    def test_an_audience_must_be_given(self):
        self.assertIn(
            "add needs audience",
            self.wrong("a value that fits", record="note", text="Hi there"),
        )

    def test_text_is_checked(self):
        self.wrong(
            "clean text",
            record="note",
            audience="alliance",
            text="See https://evil.example/x",
        )

    def test_a_change_keeps_what_is_left_out(self):
        record = self.record(
            "alliance",
            "staging",
            solar_system_id=30002537,
            system_name="Amamake",
            place="Old",
            purpose="capitals",
        )
        self.change(
            "save_group_record",
            action="change",
            record_id=record.pk,
            place="New",
            **GROUP,
        )
        record.refresh_from_db()
        self.assertEqual(
            (record.place, record.purpose, record.audience),
            ("New", "capitals", "alliance"),
        )
        self.assertEqual(AgentChange.objects.get().old["place"], "Old")

    def test_only_a_person_shows_a_record_to_more_pilots(self):
        record = self.record("fleet_commanders", text="Quiet")
        self.wrong(
            "a value that fits",
            action="change",
            record_id=record.pk,
            audience="alliance",
        )
        self.change(
            "save_group_record",
            action="change",
            record_id=self.record("alliance", text="Loud").pk,
            audience="fleet_commanders",
            **GROUP,
        )

    def test_a_long_text_changes_when_only_its_end_does(self):
        record = self.record("alliance", text="a" * 3900)
        done = self.change(
            "save_group_record",
            action="change",
            record_id=record.pk,
            text="a" * 3899 + "b",
            **GROUP,
        )
        self.assertLess(len(done["now"]), 1000)

    def test_a_record_the_pilot_cannot_see_is_one_that_is_not_there(self):
        hidden = self.record("diplomats", "agreement", text=SECRET)
        for action in ("change", "end_agreement"):
            told = self.wrong(
                "the site said no", action=action, record_id=hidden.pk
            )
            self.assertEqual(
                told,
                self.wrong(
                    "the site said no", action=action, record_id=999_999
                ),
            )

    def test_a_record_of_another_group_is_refused(self):
        record = self.record("alliance", text="About foes")
        self.wrong(
            "the site said no",
            action="change",
            record_id=record.pk,
            eve_id=PET,
            text="Moved",
        )

    def test_ending_an_agreement(self):
        pact = self.record("alliance", "agreement", text="We stay out")
        self.change(
            "save_group_record",
            action="end_agreement",
            record_id=pact.pk,
            **GROUP,
        )
        pact.refresh_from_db()
        self.assertIsNotNone(pact.ended_at)
        self.wrong(
            "nothing to change", action="end_agreement", record_id=pact.pk
        )
        self.wrong(
            "the site said no",
            action="change",
            record_id=pact.pk,
            text="Again",
        )


class MainAllianceTest(AffiliationCase):
    """A Fleet Commander asks, a Diplomacy chief decides."""

    def setUp(self):
        super().setUp()
        self.superuser()
        self.main = IntelEntity.objects.create(
            kind="alliance", eve_id=99000777, name="The Main"
        )
        IntelStanding.objects.create(
            entity=self.foe, standing="developing", talking_about="A truce"
        )

    def link(self, entity, name, status="suggested"):
        bloc = IntelBloc.objects.create(name=name, anchor=entity)
        return IntelAffiliation.objects.create(
            entity=self.foe,
            bloc=bloc,
            relation="pet",
            status=status,
            confidence=0.7,
        )

    def filed(self, **args):
        preview = self.preview("set_main_alliance", **GROUP, **args)
        data, result = self.result(
            "set_main_alliance", **GROUP, **args, **self.confirmed(preview)
        )
        self.assertFalse(result["isError"], result)
        request = AssistantRequest.objects.get(pk=data["request"])
        self.assertEqual(request.approver_group, "support.diplomacy")
        return preview

    def test_a_group_goes_under_its_main_and_keeps_its_standing(self):
        guess = self.link(
            IntelEntity.objects.create(
                kind="alliance", eve_id=99000778, name="Wrong Guess"
            ),
            "Wrong Guess",
        )
        args = {**GROUP, "action": "set", "main_alliance": "the main"}
        preview = self.filed(action="set", main_alliance="the main")
        self.assertIn("guesses: Wrong Guess", preview["current"])
        self.assertEqual(preview["after"], "The Main; guesses: none")
        self.assertTrue(IntelAffiliation.objects.filter(pk=guess.pk).exists())
        # pylint: disable-next=protected-access
        plan = affiliation_tools._plan_set_main(self.diplomat, args)
        plan.save()
        self.assertEqual(plan.now(), plan.after)
        self.assertFalse(IntelAffiliation.objects.filter(pk=guess.pk).exists())
        standing = IntelStanding.objects.get(entity=self.foe)
        self.assertEqual(
            (standing.standing, standing.talking_about),
            ("developing", "A truce"),
        )

    def test_a_likely_link_is_confirmed(self):
        row = self.link(self.main, "The Main")
        self.filed(action="confirm_link", affiliation_id=row.id)
        row.refresh_from_db()
        self.assertEqual(row.status, "suggested")
        # pylint: disable-next=protected-access
        plan = affiliation_tools._plan_confirm_link(
            self.diplomat, {**GROUP, "affiliation_id": row.id}
        )
        plan.save()
        self.assertEqual(plan.now(), "yes; guesses: none")

    def test_what_the_site_refuses_is_refused_in_the_preview(self):
        text = self.refused(
            "the site said no",
            "set_main_alliance",
            **GROUP,
            action="set",
            main_alliance="Foes",
        )
        self.assertIn("its own main alliance", text)


class CoalitionTest(AffiliationCase):
    """Many alliances under one standing: a Diplomacy chief decides."""

    def setUp(self):
        super().setUp()
        self.superuser()
        self.pets = self.named(PET, "Pets")
        self.ally = self.named(99000777, "Ally")

    @staticmethod
    def named(eve_id, name):
        return IntelEntity.objects.create(
            kind="alliance", eve_id=eve_id, name=name
        )

    def decided(self, user, **args):
        """What a chief's yes saves."""
        # pylint: disable-next=protected-access
        plan = affiliation_tools.COALITION_PLANS[args["action"]](user, args)
        plan.save()
        self.assertEqual(plan.now(), plan.after)
        return plan

    def made(self):
        self.decided(
            self.diplomat,
            action="make",
            name="The League",
            standing="frenemy",
            alliances=f"{FOE}, {PET}",
        )
        return IntelEntity.objects.get(kind="coalition")

    def test_making_one_waits_for_a_chief(self):
        self.record(kind="agreement")
        args = {
            "action": "make",
            "name": "The League",
            "standing": "frenemy",
            "alliances": f"{FOE}, {PET}",
        }
        preview = self.preview("change_coalition", **args)
        self.assertIn("covers them all", json.dumps(preview))
        self.assertIn("Foes, Pets", preview["after"])
        data, result = self.result(
            "change_coalition", **args, **self.confirmed(preview)
        )
        self.assertFalse(result["isError"], result)
        request = AssistantRequest.objects.get(pk=data["request"])
        self.assertEqual(request.approver_group, "support.diplomacy")
        self.assertFalse(IntelEntity.objects.filter(kind="coalition").exists())

    def test_alliances_come_and_go(self):
        league = self.made()
        self.decided(
            self.pilot,
            action="add",
            coalition_id=league.eve_id,
            alliances="99000777",
        )
        plan = self.decided(
            self.pilot,
            action="remove",
            coalition_id=league.eve_id,
            alliances=str(FOE),
        )
        self.assertEqual(plan.after, "Pets, Ally")

    def test_an_alliance_in_one_has_nothing_of_its_own(self):
        self.made()
        for tool, args in (
            (
                "change_standing",
                {"action": "set_standing", "standing": "enemy"},
            ),
            (
                "save_group_record",
                {
                    "action": "add",
                    "record": "agreement",
                    "audience": "alliance",
                    "we_promise": "drills",
                },
            ),
            (
                "set_main_alliance",
                {"action": "set", "main_alliance": "Ally"},
            ),
        ):
            text = self.refused("the site said no", tool, **GROUP, **args)
            self.assertIn("The League", text)
        text = self.refused(
            "the site said no",
            "change_coalition",
            action="make",
            name="Another",
            standing="enemy",
            alliances=f"{FOE}, 99000777",
        )
        self.assertIn("The League", text)

    def test_a_coalition_takes_a_standing_and_an_agreement(self):
        league = self.made()
        group = {"kind": "coalition", "eve_id": league.eve_id}
        self.change(
            "change_standing",
            action="set_standing",
            standing="friend",
            **group,
        )
        self.change(
            "save_group_record",
            action="add",
            record="agreement",
            audience="alliance",
            we_promise="drills",
            blue=False,
            **group,
        )
        listed = self.data(
            self.token(self.line), "get_affiliations", section="agreements"
        )
        self.assertIn("The League", json.dumps(listed))
        page = self.data(
            self.token(self.line),
            "get_affiliations",
            section="group",
            **group,
        )
        self.assertEqual(page["standing"], "friend")

"""Affiliations: standings, saved records, and who may see what."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.testing import auth_headers, make_community_member
from campaigns.models import Campaign, CampaignParty
from discord.models import DiscordUser
from eveonline.client import EsiResponse
from eveonline.models import EveCharacter, EveCorporation
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from intel.affiliations import resolve
from intel.affiliations.names import group_name
from intel.models import (
    IntelAffiliation,
    IntelBloc,
    IntelEntity,
    IntelRecord,
    IntelStanding,
)
from intel.standings import groups
from intel.standings.records import RecordError, parse_ships
from structures.models import EveStructure, EveStructureTimer
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

BASE = "/api/intel/standings"
FOE = 99000001
PET = 99000002


class NoEsi:
    """ESI answers, and knows only what a test tells it."""

    known: dict = {}

    def __init__(self, *_args):
        pass

    def resolve_universe_ids(self, names):
        rows = {
            key: [r for r in found if r["name"].lower() == names[0].lower()]
            for key, found in self.known.items()
        }

        class Response:
            @staticmethod
            def success():
                return True

            @staticmethod
            def results():
                return rows

        return Response()


class StandingsTestCase(TestCase):
    def setUp(self):
        resolve.invalidate()
        self.pilot = self.member("line")
        self.fc = self.member("fc", "pulse.fleet-commanders")
        self.diplomat = self.member("dip", "support.diplomacy")
        SyncCommand().handle()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.addCleanup(resolve.invalidate)
        NoEsi.known = {}
        for target in (
            "intel.standings.groups.EsiClient",
            "intel.standings.records.EsiClient",
        ):
            patcher = patch(target, NoEsi)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(groups, "group_name", side_effect=self.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.foe = IntelEntity.objects.create(
            kind="alliance", eve_id=FOE, name="Foes"
        )

    @staticmethod
    def name(kind, eve_id):
        return f"Group {eve_id}" if eve_id < 99900000 else ""

    @staticmethod
    def member(username, group_code=None):
        user = User.objects.create(username=username)
        make_community_member(user)
        if group_code:
            group = TribeGroup.objects.filter(code=group_code).first()
            if group is None:
                tribe = Tribe.objects.create(name=username, slug=username)
                group = TribeGroup.objects.create(
                    tribe=tribe, name=username, code=group_code
                )
            TribeGroupMembership.objects.create(
                user=user,
                tribe_group=group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        return user

    def call(self, method, path, user, body=None):
        return getattr(self.client, method)(
            BASE + path,
            data=body,
            content_type="application/json",
            **auth_headers(user),
        )

    def page(self, user, eve_id=FOE):
        response = self.client.get(
            f"{BASE}/alliance/{eve_id}", **auth_headers(user)
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def listed(self, user):
        response = self.client.get(BASE, **auth_headers(user))
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def save(self, user, **body):
        return self.call(
            "post",
            f"/alliance/{FOE}/records",
            user,
            {"audience": "alliance", **body},
        )

    def record(self, audience, kind="note", writer=None, **fields):
        return IntelRecord.objects.create(
            entity=self.foe,
            kind=kind,
            audience=audience,
            created_by=writer,
            **fields,
        )


class WhoSeesWhatTests(StandingsTestCase):
    def test_pilots_outside_the_alliance_see_nothing(self):
        stranger = User.objects.create(username="stranger")
        for path in ("", "/search?q=foes", f"/alliance/{FOE}"):
            response = self.client.get(BASE + path, **auth_headers(stranger))
            self.assertEqual(response.status_code, 403, path)

    def test_each_audience_reads_only_its_own(self):
        for audience in ("alliance", "fleet_commanders", "diplomats"):
            self.record(audience, text=audience)

        def seen(user):
            return {r["text"] for r in self.page(user)["records"]}

        self.assertEqual(seen(self.pilot), {"alliance"})
        self.assertEqual(seen(self.fc), {"alliance", "fleet_commanders"})
        self.assertEqual(
            seen(self.diplomat), {"alliance", "fleet_commanders", "diplomats"}
        )

    def test_a_writer_keeps_seeing_their_own(self):
        self.record("diplomats", writer=self.fc, text="Ask me first")
        self.assertEqual(len(self.page(self.fc)["records"]), 1)
        self.assertEqual(self.page(self.pilot)["records"], [])

    def test_the_list_gives_no_hint_of_what_is_hidden(self):
        IntelStanding.objects.create(entity=self.foe, standing="enemy")
        self.record(
            "fleet_commanders",
            "staging",
            system_name="Amamake",
            purpose="main",
        )
        self.record(
            "fleet_commanders",
            "structure",
            system_name="Amamake",
            type_id=35833,
        )
        hidden = self.listed(self.pilot)["groups"][0]
        self.assertEqual((hidden["stagings"], hidden["structures"]), ([], 0))
        shown = self.listed(self.fc)["groups"][0]
        self.assertEqual(shown["stagings"], ["Amamake"])
        self.assertEqual(shown["structures"], 1)
        self.assertEqual(self.page(self.pilot)["structures"], [])

    def test_more_groups_and_records_cost_no_more_queries(self):
        def fill(number):
            entity = IntelEntity.objects.create(
                kind="alliance", eve_id=99000500 + number, name=f"G{number}"
            )
            IntelStanding.objects.create(entity=entity, standing="enemy")
            for kind in ("staging", "structure"):
                IntelRecord.objects.create(
                    entity=entity,
                    kind=kind,
                    audience="alliance",
                    created_by=self.fc,
                    system_name="Huola",
                )
            self.record("alliance", writer=self.member(f"writer{number}"))
            self.record("alliance", "agreement").parties.add(entity)

        def cost(read):
            clear_feature_cache()
            resolve.invalidate()
            with CaptureQueriesContext(connection) as queries:
                read(self.pilot)
            return len(queries)

        fill(1)
        before = cost(self.listed), cost(self.page)
        for number in range(2, 6):
            fill(number)
        self.assertEqual((cost(self.listed), cost(self.page)), before)

    def test_a_hidden_record_is_not_there_for_who_cannot_see_it(self):
        record = self.record("diplomats", text="Secret")
        path = f"/records/{record.id}"
        body = {"audience": "alliance", "text": "Mine now"}
        self.assertEqual(
            self.call("patch", path, self.fc, body).status_code, 404
        )
        self.assertEqual(self.call("delete", path, self.fc).status_code, 404)
        record.refresh_from_db()
        self.assertEqual(record.text, "Secret")

    def test_other_pilots_change_nothing(self):
        record = self.record("alliance", text="Hi")
        group = f"/alliance/{FOE}"
        calls = (
            ("put", group, {"standing": "friend"}),
            ("delete", group, None),
            ("post", f"{group}/read", None),
            (
                "post",
                f"{group}/records",
                {"kind": "note", "audience": "alliance", "text": "x"},
            ),
            ("post", "/campaign", {"campaign_id": 1}),
            (
                "patch",
                f"/records/{record.id}",
                {"audience": "alliance", "text": "x"},
            ),
            ("delete", f"/records/{record.id}", None),
        )
        for method, path, body in calls:
            response = self.call(method, path, self.pilot, body)
            self.assertEqual(response.status_code, 403, (method, path))
        self.assertFalse(IntelStanding.objects.exists())


class StandingTests(StandingsTestCase):
    def test_set_change_and_remove(self):
        path = f"/alliance/{FOE}"
        for standing in ("enemy", "developing"):
            response = self.call("put", path, self.fc, {"standing": standing})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(self.page(self.pilot)["standing"], standing)
        self.record("alliance", text="Kept")
        self.call("delete", path, self.diplomat)
        (left,) = self.listed(self.pilot)["groups"]
        self.assertIsNone(left["standing"])
        page = self.page(self.pilot)
        self.assertIsNone(page["standing"])
        self.assertEqual(len(page["records"]), 1)

    def talks(self, user=None, **body):
        path = f"/alliance/{FOE}"
        response = self.call(
            "put", path, user or self.fc, {"standing": "developing", **body}
        )
        self.assertEqual(response.status_code, 200, response.content)
        (listed,) = self.listed(self.pilot)["groups"]
        self.assertEqual(
            self.page(self.pilot)["talking_about"], listed["talking_about"]
        )
        return listed["talking_about"]

    def test_everyone_reads_what_we_talk_about_with_a_developing_group(self):
        self.assertEqual(self.talks(), "")
        text = "docking in Huola"
        self.assertEqual(self.talks(talking_about=" docking  in Huola "), text)
        # A caller that doesn't send it keeps it; an empty one clears it.
        self.assertEqual(self.talks(self.diplomat), text)
        self.assertEqual(self.talks(talking_about=""), "")

    def test_what_we_talk_about_goes_with_the_developing_standing(self):
        self.talks(talking_about="docking in Huola")
        gone = {"standing": "friend", "talking_about": "docking in Huola"}
        self.assertEqual(self.talks(**gone), "")
        self.assertEqual(self.talks(), "")

    def test_what_we_talk_about_is_one_short_line(self):
        response = self.call(
            "put",
            f"/alliance/{FOE}",
            self.fc,
            {"standing": "developing", "talking_about": "x" * 81},
        )
        self.assertEqual(response.status_code, 422)
        self.assertFalse(IntelStanding.objects.exists())

    def test_a_main_alliance_is_set_and_cleared(self):
        IntelEntity.objects.create(
            kind="alliance", eve_id=PET, name="Little Foes"
        )
        path = f"/alliance/{PET}"
        body = {"standing": "enemy", "main_alliance": "foes"}
        self.assertEqual(
            self.call("put", path, self.fc, body).status_code, 200
        )
        page = self.page(self.fc, PET)
        self.assertEqual(page["main_alliance"], "Foes")
        self.assertEqual(
            [(r["name"], r["relation"]) for r in page["flies_with"]],
            [("Foes", "main")],
        )
        self.assertEqual(
            [r["name"] for r in self.page(self.fc)["flies_with"]],
            ["Little Foes"],
        )
        # Saving the same form again changes nothing.
        self.call("put", path, self.fc, body)
        self.assertEqual(IntelAffiliation.objects.count(), 1)
        self.call("put", path, self.fc, {**body, "main_alliance": ""})
        self.assertEqual(self.page(self.fc, PET)["flies_with"], [])

    def test_a_main_alliance_must_exist_and_be_another(self):
        for name in ("Nobody At All", "Foes"):
            response = self.call(
                "put",
                f"/alliance/{FOE}",
                self.fc,
                {"standing": "enemy", "main_alliance": name},
            )
            self.assertEqual(response.status_code, 400, name)
        self.assertFalse(IntelStanding.objects.exists())

    def test_fleet_commanders_confirm_who_flies_with_them(self):
        bloc = IntelBloc.objects.create(name="Foes", anchor=self.foe)
        pet = IntelEntity.objects.create(
            kind="alliance", eve_id=PET, name="Little Foes"
        )
        row = IntelAffiliation.objects.create(
            entity=pet, bloc=bloc, relation="pet", evidence={"share": 0.58}
        )
        resolve.invalidate()
        (shown,) = self.page(self.fc)["flies_with"]
        self.assertTrue(shown["likely"])
        self.assertEqual(shown["share"], 0.58)
        # Other pilots see who, not the evidence.
        (shown,) = self.page(self.pilot)["flies_with"]
        self.assertTrue(shown["likely"])
        for field in ("share", "since", "affiliation_id"):
            self.assertIsNone(shown[field], field)
        path = f"/api/intel/affiliations/{row.id}/decision"

        def decide(user, status):
            return self.client.post(
                path,
                data={"status": status},
                content_type="application/json",
                **auth_headers(user),
            ).status_code

        self.assertEqual(decide(self.pilot, "confirmed"), 403)
        self.assertEqual(decide(self.fc, "confirmed"), 200)
        self.assertFalse(self.page(self.fc)["flies_with"][0]["likely"])
        self.assertEqual(decide(self.fc, "rejected"), 200)
        self.assertEqual(self.page(self.fc)["flies_with"], [])

    def set_main(self, eve_id, name, user=None):
        return self.call(
            "put",
            f"/alliance/{eve_id}",
            user or self.fc,
            {"standing": "enemy", "main_alliance": name},
        )

    def group(self, eve_id, name, kind="alliance"):
        return IntelEntity.objects.create(kind=kind, eve_id=eve_id, name=name)

    def test_a_main_that_flies_under_another_is_refused(self):
        self.group(PET, "Little Foes")
        self.group(PET + 1, "Tiny Foes")
        self.assertEqual(self.set_main(PET, "Foes").status_code, 200)
        response = self.set_main(PET + 1, "Little Foes")
        self.assertEqual(response.status_code, 400)
        self.assertIn("flies under Foes", response.json()["detail"])
        # The main keeps its home, and can't go under one of its own.
        bloc = resolve.bloc_for_group("alliance", PET)
        self.assertEqual(bloc["name"], "Foes")
        self.group(PET + 2, "Big Foes")
        response = self.set_main(FOE, "Big Foes")
        self.assertEqual(response.status_code, 400)
        self.assertIn("fly under Foes", response.json()["detail"])

    def test_a_group_with_only_guesses_under_it_brings_them_along(self):
        little = self.group(PET, "Little Foes")
        tiny = self.group(PET + 1, "Tiny Foes")
        own = IntelBloc.objects.create(name="Little Foes", anchor=little)
        IntelAffiliation.objects.create(entity=tiny, bloc=own, relation="pet")
        self.assertEqual(self.set_main(PET, "Foes").status_code, 200)
        page = self.page(self.fc, PET)
        self.assertEqual(page["main_alliance"], "Foes")
        self.assertEqual(
            [r["name"] for r in page["flies_with"]], ["Foes", "Tiny Foes"]
        )

    def test_the_standing_changes_while_the_main_is_a_corporation(self):
        pet = self.group(PET, "Little Foes")
        corp = self.group(98000099, "Foe Holding", "corporation")
        bloc = IntelBloc.objects.create(name="Foe Holding", anchor=corp)
        IntelAffiliation.objects.create(
            entity=pet, bloc=bloc, relation="pet", status="confirmed"
        )
        self.assertEqual(self.set_main(PET, "Foe Holding").status_code, 200)
        self.assertEqual(
            self.page(self.fc, PET)["main_alliance"], "Foe Holding"
        )

    def test_fleet_commanders_leave_pilots_and_corrections_alone(self):
        bloc = IntelBloc.objects.create(name="Foes", anchor=self.foe)
        rows = [
            IntelAffiliation.objects.create(
                entity=entity, bloc=bloc, relation="pet"
            )
            for entity in (
                self.group(PET, "Little Foes"),
                self.group(5, "Some Pilot", "character"),
            )
        ]
        for row, body, status in (
            (rows[0], {"status": "confirmed", "relation": "ally"}, 403),
            (rows[1], {"status": "confirmed"}, 404),
        ):
            response = self.client.post(
                f"/api/intel/affiliations/{row.id}/decision",
                data=body,
                content_type="application/json",
                **auth_headers(self.fc),
            )
            self.assertEqual(response.status_code, status)
            row.refresh_from_db()
            self.assertEqual(row.status, "suggested")


class OpeningTests(StandingsTestCase):
    def test_a_group_only_an_editor_looked_at_is_not_suggested(self):
        IntelEntity.objects.create(
            kind="alliance", eve_id=PET, name="Quiet Choir"
        )

        def found(user):
            response = self.client.get(
                f"{BASE}/search?q=choir", **auth_headers(user)
            )
            return [r["name"] for r in response.json()["results"]]

        self.assertEqual(found(self.pilot), [])
        self.assertEqual(found(self.fc), ["Quiet Choir"])

    def test_the_id_of_something_else_is_no_group(self):
        rows = [{"id": 98000099, "category": "corporation", "name": "Acme"}]
        with patch(
            "intel.affiliations.names.EsiClient.resolve_universe_names",
            return_value=EsiResponse(200, data=rows),
        ):
            self.assertEqual(group_name("corporation", 98000099), "Acme")
            self.assertEqual(group_name("alliance", 98000099), "")

    def test_search_finds_saved_seen_and_any_group_in_eve(self):
        IntelStanding.objects.create(entity=self.foe, standing="enemy")
        IntelEntity.objects.create(kind="character", eve_id=5, name="Foes Alt")
        NoEsi.known = {"alliances": [{"id": 77, "name": "Quiet Tide"}]}

        def search(q):
            return self.client.get(
                f"{BASE}/search", {"q": q}, **auth_headers(self.pilot)
            ).json()["results"]

        self.assertEqual(
            search("foe"),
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
        self.assertEqual(search("quiet tide")[0]["standing"], None)
        self.assertEqual(search("quiet tide")[0]["id"], 77)
        self.assertEqual(search("fo"), [])

    def test_our_own_alliance_is_not_a_group(self):
        ours = groups.MINMATAR_FLEET_ALLIANCE_ID
        response = self.client.get(
            f"{BASE}/alliance/{ours}", **auth_headers(self.fc)
        )
        self.assertEqual(response.status_code, 404)

    def test_an_unknown_group_is_read_when_an_fc_opens_it(self):
        self.assertEqual(self.page(self.pilot, 98)["name"], "Group 98")
        self.assertFalse(IntelEntity.objects.filter(eve_id=98).exists())
        self.assertTrue(self.page(self.fc, 98)["reading"])
        entity = IntelEntity.objects.get(eve_id=98)
        self.assertEqual(entity.status, IntelEntity.Status.QUEUED)

    def test_a_group_already_read_is_not_queued_again(self):
        self.foe.investigated_at = timezone.now()
        self.foe.status = IntelEntity.Status.DONE
        self.foe.save()
        self.assertFalse(self.page(self.fc)["reading"])
        self.foe.refresh_from_db()
        self.assertEqual(self.foe.status, IntelEntity.Status.DONE)
        self.call("post", f"/alliance/{FOE}/read", self.fc)
        self.foe.refresh_from_db()
        self.assertEqual(self.foe.status, IntelEntity.Status.QUEUED)


class FirstDayTests(StandingsTestCase):
    def campaign(self, **fields):
        now = timezone.now()
        campaign = Campaign.objects.create(
            name="Example",
            slug="example",
            status="active",
            start_at=now,
            end_at=now + timedelta(days=30),
            **fields,
        )
        for name, side, eve_id in (
            ("Pals", "ally", 11),
            ("Foes", "enemy", FOE),
            ("Bystanders", "third_party", 13),
            ("Us", "ally", groups.MINMATAR_FLEET_ALLIANCE_ID),
        ):
            CampaignParty.objects.create(
                campaign=campaign,
                kind="alliance",
                side=side,
                alliance_id=eve_id,
                name=name,
            )
        return campaign

    def test_a_campaign_gives_the_first_standings(self):
        campaign = self.campaign()
        self.assertIsNone(self.listed(self.pilot)["campaign"])
        offer = self.listed(self.fc)["campaign"]
        self.assertEqual(
            {(g["name"], g["standing"]) for g in offer["groups"]},
            {("Pals", "friend"), ("Foes", "enemy")},
        )
        response = self.call(
            "post", "/campaign", self.fc, {"campaign_id": campaign.id}
        )
        self.assertEqual(response.json(), {"added": 2})
        listed = self.listed(self.fc)
        self.assertEqual(len(listed["groups"]), 2)
        self.assertIsNone(listed["campaign"])

    def test_a_standing_somebody_set_stays(self):
        campaign = self.campaign()
        IntelStanding.objects.create(entity=self.foe, standing="frenemy")
        response = self.call(
            "post", "/campaign", self.fc, {"campaign_id": campaign.id}
        )
        self.assertEqual(response.json(), {"added": 1})
        self.assertEqual(self.page(self.fc)["standing"], "frenemy")

    def test_an_undisclosed_campaign_is_not_named(self):
        self.campaign(undisclosed=True)
        self.assertIsNone(self.listed(self.fc)["campaign"])


AMAMAKE = 30002537


class SavingTests(StandingsTestCase):
    def test_a_staging_is_saved_changed_and_removed(self):
        response = self.save(
            self.fc,
            kind="staging",
            system_id=AMAMAKE,
            place="Their Fortizar",
            purpose="capitals",
            audience="fleet_commanders",
        )
        self.assertEqual(response.status_code, 200, response.content)
        saved = response.json()
        self.assertEqual(saved["system_name"], "Amamake")
        path = f"/records/{saved['id']}"
        response = self.call(
            "patch",
            path,
            self.diplomat,
            {
                "audience": "alliance",
                "system_id": AMAMAKE,
                "purpose": "main",
            },
        )
        self.assertEqual(response.json()["purpose"], "main")
        self.assertEqual(len(self.page(self.pilot)["records"]), 1)
        self.assertEqual(self.call("delete", path, self.fc).status_code, 200)
        self.assertEqual(self.page(self.fc)["records"], [])
        self.assertEqual(IntelRecord.all_objects.count(), 1)

    def test_what_cannot_be_saved_says_why(self):
        refused = (
            {"kind": "staging", "system_id": 5},
            {"kind": "structure", "system_id": AMAMAKE, "type_id": 587},
            {"kind": "ship_cache", "system_id": AMAMAKE, "ships": "  "},
            {"kind": "note", "text": "   "},
            {"kind": "contact"},
            {"kind": "contact", "pilot": "Nobody"},
        )
        for body in refused:
            response = self.save(self.fc, **body)
            self.assertEqual(response.status_code, 400, body)
            self.assertTrue(response.json()["detail"])
        self.assertFalse(IntelRecord.objects.exists())

    def test_a_contact_gets_its_discord_name(self):
        EveCharacter.objects.create(
            character_id=1, character_name="Edda Tarn", user=self.pilot
        )
        EveCharacter.objects.create(character_id=2, character_name="Tovi")
        DiscordUser.objects.create(
            id=123456789012345678, discord_tag="eddatarn", user=self.pilot
        )
        body = {
            "kind": "contact",
            "pilot": "edda tarn",
            "role": "Their diplomat",
            "our_pilot": "Tovi",
            "audience": "diplomats",
        }
        saved = self.save(self.diplomat, **body).json()
        self.assertEqual(saved["discord_name"], "eddatarn")
        # A string: too long for a JavaScript number.
        self.assertEqual(saved["discord_id"], "123456789012345678")
        self.assertEqual(saved["our_character_name"], "Tovi")
        # Another name typed by hand isn't linked to that account.
        saved = self.save(self.diplomat, **body, discord_name="@other").json()
        self.assertEqual(saved["discord_name"], "other")
        self.assertIsNone(saved["discord_id"])


class ShipTests(TestCase):
    def test_typed_ships(self):
        self.assertEqual(
            [
                (s["name"], s["count"])
                for s in parse_ships("40 Abaddon\n12x damnation\nabaddon 2")
            ],
            [("Abaddon", 42), ("Damnation", 12)],
        )

    def test_a_dscan_keeps_the_ships_only(self):
        scan = (
            "24692\tBig\tAbaddon\t1 km\n"
            "24692\tBigger\tAbaddon\t1 km\n"
            "35833\tHome\tFortizar\t1 km"
        )
        self.assertEqual(
            parse_ships(scan),
            [{"type_id": 24692, "name": "Abaddon", "count": 2}],
        )

    def test_what_is_not_a_ship_is_named(self):
        with self.assertRaisesMessage(RecordError, "40 Abadon"):
            parse_ships("40 Abadon")


class KnownStructureTests(StandingsTestCase):
    def report(self, structure_id, **fields):
        return EveStructure.objects.create(
            id=structure_id,
            system_id=30002537,
            system_name="Amamake",
            type_id=35833,
            type_name="Fortizar",
            name=fields.pop("name", "Amamake - Home"),
            source="reported",
            visibility="alliance",
            reported_at=timezone.now(),
            **{"owner_alliance_name": "FOES ", **fields},
        )

    def test_reported_and_saved_structures_are_one_list(self):
        home = self.report(-1, owner_alliance_name="foes")
        self.report(-2, owner_alliance_name="Others")
        self.record(
            "alliance",
            "structure",
            solar_system_id=30002537,
            system_name="Amamake",
            type_id=35833,
        )
        self.record(
            "alliance",
            "structure",
            solar_system_id=30002538,
            system_name="Vard",
            type_id=81080,
            place="IV",
        )
        at = timezone.now() + timedelta(days=1)
        EveStructureTimer.objects.create(
            name=home.name,
            state="armor",
            type="fortizar",
            timer=at,
            system_name="Amamake",
            structure=home,
        )
        IntelStanding.objects.create(entity=self.foe, standing="enemy")
        rows = self.page(self.pilot)["structures"]
        self.assertEqual(
            sorted(r["type_name"] for r in rows),
            ["Fortizar", "Orbital Skyhook"],
        )
        fortizar = next(r for r in rows if r["type_name"] == "Fortizar")
        self.assertEqual(fortizar["state"], "armor")
        self.assertIsNotNone(fortizar["timer"])
        self.assertEqual(self.listed(self.pilot)["groups"][0]["structures"], 2)

    def test_a_corporation_we_track_has_its_reported_structures(self):
        tracked = EveCorporation.objects.create(
            corporation_id=98000099, name="Foe Holding"
        )
        self.report(-1, owner_alliance_name="", corporation=tracked)
        self.report(-2, owner_alliance_name="")
        # Nobody's structures aren't a nameless group's.
        for eve_id, name in ((98000099, "Foe Holding"), (98000098, "")):
            entity = IntelEntity.objects.create(
                kind="corporation", eve_id=eve_id, name=name
            )
            IntelStanding.objects.create(entity=entity, standing="enemy")
        counts = {
            g["id"]: g["structures"] for g in self.listed(self.pilot)["groups"]
        }
        self.assertEqual(counts, {98000099: 1, 98000098: 0})
        response = self.client.get(
            f"{BASE}/corporation/98000099", **auth_headers(self.pilot)
        )
        self.assertEqual(len(response.json()["structures"]), 1)

    def test_a_structure_not_shared_with_the_alliance_stays_hidden(self):
        self.report(-1, owner_alliance_name="Foes")
        EveStructure.objects.update(visibility="private")
        self.assertEqual(self.page(self.pilot)["structures"], [])

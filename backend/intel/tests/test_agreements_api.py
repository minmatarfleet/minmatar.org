"""Agreements on Affiliations: what each side promised, who sees it, and the
warnings when EVE disagrees."""

from datetime import timedelta
from unittest.mock import patch

import factory
from django.contrib.auth.models import Permission
from django.db import connection
from django.db.models import signals
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from esi.models import Scope, Token

from eveonline.client import EsiResponse
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from eveuniverse.models import EveRegion
from groups.helpers.feature_access import clear_feature_cache
from groups.models import UserCommunityStatus
from intel.models import (
    IntelContactList,
    IntelEntity,
    IntelRecord,
    IntelStanding,
)
from intel.standings import agreements
from intel.tests.test_standings_api import FOE, StandingsTestCase

ALLIANCE = 99011978
OTHER = 99000071
NORTHLIGHT, EASTMARK = 10009901, 10009902
NOTHING = {"no_shooting": [], "regions": [], "no_warmongering": False}


class AgreementsTestCase(StandingsTestCase):
    def setUp(self):
        super().setUp()
        self.other = IntelEntity.objects.create(
            kind="alliance", eve_id=OTHER, name="Others"
        )
        self.today = timezone.now().date()
        EveRegion.objects.create(id=NORTHLIGHT, name="Northlight")
        EveRegion.objects.create(id=EASTMARK, name="Eastmark")

    def agree(self, user=None, **body):
        return self.save(
            user or self.fc,
            **{
                "kind": "agreement",
                "we_promised": {"no_shooting": ["miners", "drills"]},
                "they_promised": {"no_warmongering": True},
                "blue": True,
                "groups": [
                    {"kind": "alliance", "id": FOE},
                    {"kind": "alliance", "id": OTHER},
                ],
                **body,
            },
        )

    def saved(self, **body) -> dict:
        response = self.agree(**body)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def contacts(self, age=timedelta(0), **standings):
        IntelContactList.objects.update_or_create(
            alliance_id=ALLIANCE,
            defaults={
                "read_at": timezone.now() - age,
                "standings": {
                    key.replace("_", ":"): value
                    for key, value in standings.items()
                },
            },
        )

    def warning(self, user=None):
        return self.page(user or self.fc)["blue_warning"]


class AgreementTests(AgreementsTestCase):
    def test_it_is_on_the_page_and_line_of_every_group_in_it(self):
        for group in (self.foe, self.other):
            IntelStanding.objects.create(entity=group, standing="frenemy")
        until = (self.today + timedelta(days=4)).isoformat()
        self.saved(until=until, agreed_with="Edda Tarn")
        for eve_id in (FOE, OTHER):
            [record] = self.page(self.pilot, eve_id)["records"]
            self.assertEqual(
                {group["id"] for group in record["groups"]}, {FOE, OTHER}
            )
            self.assertEqual(record["until"], until)
            self.assertIsNone(record["ended_on"])
        self.assertEqual(
            [g["we_promised"] for g in self.listed(self.pilot)["groups"]],
            [{**NOTHING, "no_shooting": ["drills", "miners"]}] * 2,
        )

    def test_who_cannot_see_it_gets_no_hint_on_any_page_or_line(self):
        for group in (self.foe, self.other):
            IntelStanding.objects.create(entity=group, standing="neutral")
        self.contacts()
        self.saved(user=self.diplomat, audience="strategic")
        for user in (self.pilot, self.fc):
            for eve_id in (FOE, OTHER):
                page = self.page(user, eve_id)
                self.assertEqual(page["records"], [])
                self.assertIsNone(page["blue_warning"])
            for group in self.listed(user)["groups"]:
                self.assertEqual(group["we_promised"], NOTHING)
        self.assertEqual(self.warning(self.diplomat)["state"], "not_blue")

    def test_what_is_missing_is_said(self):
        yesterday = (self.today - timedelta(days=1)).isoformat()
        for body, problem in (
            ({"we_promised": {}, "they_promised": {}}, "Tick what each side"),
            ({"we_promised": {"region_ids": [1]}}, "Pick a region"),
            ({"they_promised": {"region_ids": [1]}}, "Pick a region"),
            ({"blue": None}, "blue in EVE"),
            ({"until": yesterday}, "isn't over yet"),
        ):
            response = self.agree(**body)
            self.assertEqual(response.status_code, 400, body)
            self.assertIn(problem, response.json()["detail"])
        self.assertFalse(IntelRecord.objects.exists())

    def test_a_pilot_cannot_add_or_end_one(self):
        self.assertEqual(self.agree(user=self.pilot).status_code, 403)
        end = f"/records/{self.saved()['id']}/end"
        self.assertEqual(self.call("post", end, self.pilot).status_code, 403)

    def test_an_fc_cannot_end_one_they_cannot_see(self):
        saved = self.saved(user=self.diplomat, audience="strategic")
        end = f"/records/{saved['id']}/end"
        self.assertEqual(self.call("post", end, self.fc).status_code, 404)

    def test_the_first_group_can_leave_from_another_groups_page(self):
        saved = self.saved()
        change = {
            "audience": "alliance",
            "we_promised": {"region_ids": [NORTHLIGHT]},
            "blue": False,
            "groups": [{"kind": "alliance", "id": OTHER}],
        }
        response = self.call(
            "patch", f"/records/{saved['id']}", self.fc, change
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.page(self.fc)["records"], [])
        [record] = self.page(self.fc, OTHER)["records"]
        self.assertEqual(
            record["we_promised"],
            {**NOTHING, "regions": [{"id": NORTHLIGHT, "name": "Northlight"}]},
        )
        self.assertEqual(record["they_promised"], NOTHING)
        self.assertEqual([g["id"] for g in record["groups"]], [OTHER])

    def test_an_ended_one_is_kept_and_cannot_be_changed(self):
        IntelStanding.objects.create(entity=self.foe, standing="frenemy")
        saved = self.saved()
        end = f"/records/{saved['id']}/end"
        self.assertEqual(self.call("post", end, self.fc).status_code, 200)
        [record] = self.page(self.pilot)["records"]
        self.assertEqual(record["ended_on"], self.today.isoformat())
        self.assertEqual(
            self.listed(self.pilot)["groups"][0]["we_promised"], NOTHING
        )
        response = self.call(
            "patch",
            f"/records/{saved['id']}",
            self.fc,
            {
                "audience": "alliance",
                "we_promised": {"no_warmongering": True},
                "blue": True,
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_it_holds_through_its_last_day(self):
        self.saved(until=self.today.isoformat())
        self.assertIsNone(self.page(self.fc)["records"][0]["ended_on"])
        yesterday = self.today - timedelta(days=1)
        IntelRecord.objects.update(until=yesterday)
        self.assertEqual(
            self.page(self.fc)["records"][0]["ended_on"],
            yesterday.isoformat(),
        )


class PromiseTests(AgreementsTestCase):
    def test_each_side_has_its_own(self):
        saved = self.saved(
            we_promised={
                "no_shooting": ["pocos", "xl_structures"],
                "region_ids": [NORTHLIGHT, EASTMARK],
            },
            they_promised={"no_warmongering": True},
        )
        self.assertEqual(
            saved["we_promised"],
            {
                "no_shooting": ["xl_structures", "pocos"],
                "regions": [
                    {"id": EASTMARK, "name": "Eastmark"},
                    {"id": NORTHLIGHT, "name": "Northlight"},
                ],
                "no_warmongering": False,
            },
        )
        self.assertEqual(
            saved["they_promised"], {**NOTHING, "no_warmongering": True}
        )
        self.assertEqual(saved["text"], "")

    def test_everything_covers_the_rest(self):
        saved = self.saved(
            we_promised={"no_shooting": ["drills", "everything"]}
        )
        self.assertEqual(saved["we_promised"]["no_shooting"], ["everything"])

    def test_one_side_is_enough(self):
        self.saved(we_promised={})
        IntelStanding.objects.create(entity=self.foe, standing="frenemy")
        [listed] = [
            g for g in self.listed(self.pilot)["groups"] if g["id"] == FOE
        ]
        self.assertEqual(listed["we_promised"], NOTHING)

    def test_the_list_joins_what_we_promised_in_every_agreement(self):
        self.saved(they_promised={"no_shooting": ["capitals"]})
        self.saved(
            we_promised={
                "no_shooting": ["drills", "pocos"],
                "region_ids": [NORTHLIGHT],
            }
        )
        # Ended, and one this pilot may not see.
        over = self.saved(we_promised={"no_warmongering": True})
        self.call("post", f"/records/{over['id']}/end", self.fc)
        self.saved(
            audience="strategic", we_promised={"no_shooting": ["everything"]}
        )
        for group in self.listed(self.pilot)["groups"]:
            self.assertEqual(
                group["we_promised"],
                {
                    "no_shooting": ["drills", "pocos", "miners"],
                    "regions": [{"id": NORTHLIGHT, "name": "Northlight"}],
                    "no_warmongering": False,
                },
            )
        self.assertEqual(
            self.listed(self.fc)["groups"][0]["we_promised"]["no_shooting"],
            ["everything"],
        )

    def test_other_records_have_no_promises(self):
        note = self.save(
            self.fc, kind="note", text="Hi", audience="alliance"
        ).json()
        self.assertIsNone(note["we_promised"])
        self.assertIsNone(note["they_promised"])


class AudienceTests(AgreementsTestCase):
    """One agreement for each audience, and how many of them a pilot reads."""

    ALL = ["alliance", "members", "leaders", "strategic"]

    def setUp(self):
        super().setUp()
        for audience in self.ALL:
            self.saved(user=self.diplomat, audience=audience)
        self.ours, _ = EveAlliance.objects.get_or_create(
            alliance_id=ALLIANCE, defaults={"name": "Us"}
        )

    def reads(self, user) -> list[str]:
        seen = {r["audience"] for r in self.page(user)["records"]}
        self.assertEqual(seen, set(self.ALL[: len(seen)]), "a gap")
        return self.ALL[: len(seen)]

    def status(self, user, status):
        # In bulk: saving one syncs their Discord roles.
        UserCommunityStatus.objects.bulk_create(
            [UserCommunityStatus(user=user, status=status)]
        )

    def character(self, user, character_id=90000501) -> EveCharacter:
        return EveCharacter.objects.create(
            character_id=character_id, character_name="Edda", user=user
        )

    def corporation(self, alliance, **fields) -> EveCorporation:
        corporation = EveCorporation.objects.create(
            corporation_id=98000501, name="Ours"
        )
        EveCorporation.objects.filter(pk=corporation.pk).update(
            alliance=alliance, **fields
        )
        return corporation

    def test_the_list_asks_no_more_for_more_agreements(self):
        def queries():
            with CaptureQueriesContext(connection) as found:
                self.call("get", "", self.diplomat)
            return len(found)

        queries()  # Warms the feature cache.
        before = queries()
        for audience in self.ALL:
            self.saved(user=self.diplomat, audience=audience)
        self.assertEqual(queries(), before)

    def test_a_trial_reads_only_what_is_for_everyone(self):
        self.status(self.pilot, "trial")
        self.assertEqual(self.reads(self.pilot), self.ALL[:1])
        UserCommunityStatus.objects.all().delete()
        self.assertEqual(self.reads(self.pilot), self.ALL[:1])

    def test_a_full_member(self):
        self.status(self.pilot, "active")
        self.assertEqual(self.reads(self.pilot), self.ALL[:2])

    def test_a_pilot_on_leave_cannot_open_the_page(self):
        self.status(self.pilot, "on_leave")
        response = self.call("get", f"/alliance/{FOE}", self.pilot)
        self.assertEqual(response.status_code, 403)

    def test_a_fleet_commander_reads_as_the_member_they_are(self):
        self.status(self.fc, "active")
        self.assertEqual(self.reads(self.fc), self.ALL[:2])

    def test_someone_from_outside_the_alliance_is_not_a_member(self):
        with factory.django.mute_signals(
            signals.pre_delete, signals.post_delete
        ):
            self.fc.useraffiliation_set.all().delete()
        self.status(self.fc, "active")
        self.assertEqual(self.reads(self.fc), self.ALL[:1])

    def test_a_ceo(self):
        self.corporation(self.ours, ceo=self.character(self.pilot))
        self.assertEqual(self.reads(self.pilot), self.ALL[:3])

    def test_a_director(self):
        corporation = self.corporation(self.ours)
        corporation.directors.add(self.character(self.pilot))
        self.assertEqual(self.reads(self.pilot), self.ALL[:3])

    def test_a_ceo_of_an_associate_corporation_is_not_one(self):
        build = EveAlliance.objects.create(alliance_id=99099501, name="Them")
        self.corporation(build, ceo=self.character(self.pilot))
        self.assertEqual(self.reads(self.pilot), self.ALL[:1])

    def test_the_executor(self):
        self.character(self.pilot, 777)
        with override_settings(ALLIANCE_EXECUTOR_CHARACTER_ID=777):
            self.assertEqual(self.reads(self.pilot), self.ALL)
        self.assertEqual(self.reads(self.pilot), self.ALL[:1])

    def test_a_strategic_fc(self):
        self.pilot.user_permissions.add(
            Permission.objects.get(codename="manage_any_fleet")
        )
        clear_feature_cache()
        self.assertEqual(self.reads(self.pilot), self.ALL)

    def test_a_diplomat(self):
        self.assertEqual(self.reads(self.diplomat), self.ALL)

    def test_a_writer_keeps_seeing_their_own(self):
        saved = self.saved(audience="strategic")
        seen = [r["id"] for r in self.page(self.fc)["records"]]
        self.assertIn(saved["id"], seen)
        self.assertEqual(len(seen), 2)

    def test_agreements_and_the_rest_have_their_own_audiences(self):
        page = self.page(self.fc)
        self.assertEqual(page["saves_agreements_for"], self.ALL)
        self.assertEqual(
            page["saves_for"], ["alliance", "fleet_commanders", "diplomats"]
        )
        self.assertEqual(self.page(self.pilot)["saves_agreements_for"], [])
        for audience in ("fleet_commanders", "diplomats"):
            self.assertEqual(self.agree(audience=audience).status_code, 403)
        for audience in ("members", "leaders", "strategic"):
            response = self.save(
                self.fc, kind="note", text="Hi", audience=audience
            )
            self.assertEqual(response.status_code, 403)


class BlueInEveTests(AgreementsTestCase):
    def test_agreed_but_not_blue(self):
        self.saved()
        self.assertIsNone(self.warning(), "contacts were never read")
        self.contacts(alliance_99000001=-5.0)
        self.assertEqual(self.warning()["state"], "not_blue")
        self.assertIsNone(self.warning(self.pilot))
        self.contacts(alliance_99000001=5.0)
        self.assertIsNone(self.warning())

    def test_ended_but_still_blue(self):
        saved = self.saved()
        self.contacts(alliance_99000001=10.0)
        self.call("post", f"/records/{saved['id']}/end", self.fc)
        self.assertEqual(
            self.warning(),
            {
                "state": "still_blue",
                "ended_on": self.today.isoformat(),
                "alliances": [],
            },
        )
        # A friend stays blue without an agreement.
        IntelStanding.objects.create(entity=self.foe, standing="friend")
        self.assertIsNone(self.warning())

    def test_still_blue_for_an_agreement_the_fc_cannot_see(self):
        saved = self.saved()
        self.call("post", f"/records/{saved['id']}/end", self.fc)
        self.saved(user=self.diplomat, audience="strategic")
        self.contacts(alliance_99000001=10.0)
        self.assertIsNone(self.warning())

    def test_old_contacts_warn_about_nothing(self):
        self.saved()
        self.contacts(age=timedelta(hours=7))
        self.assertIsNone(self.warning())

    def test_a_corporation_is_blue_with_its_alliance(self):
        corporation = IntelEntity.objects.create(
            kind="corporation",
            eve_id=98000001,
        )
        agreed = [IntelRecord(kind="agreement", blue=True)]
        self.contacts(alliance_99000001=5.0)
        self.assertIsNone(
            agreements.blue_warning(corporation, agreed), "alliance unknown"
        )
        IntelContactList.objects.update(alliances={"98000001": FOE})
        self.assertIsNone(agreements.blue_warning(corporation, agreed))
        # Its alliance is blue for its own reasons, not left over from ours.
        ended = [IntelRecord(kind="agreement", blue=True, until="2026-01-01")]
        ended[0].until = self.today - timedelta(days=1)
        self.assertIsNone(agreements.blue_warning(corporation, ended))
        IntelContactList.objects.update(alliances={"98000001": None})
        self.assertIsNotNone(agreements.blue_warning(corporation, agreed))
        self.contacts(alliance_99000001=5.0, corporation_98000001=-5.0)
        self.assertIsNotNone(agreements.blue_warning(corporation, agreed))


class ReadContactsTests(AgreementsTestCase):
    def read(self, *responses, readers=(1, 2)):
        with (
            patch.object(
                agreements, "_contact_readers", return_value=list(readers)
            ),
            patch.object(agreements, "EsiClient") as client,
        ):
            get = client.return_value.get_alliance_contacts
            get.side_effect = responses
            return agreements.read_contacts(), get.call_count

    def test_nothing_is_asked_while_nobody_should_be_blue(self):
        self.saved(blue=False)
        self.assertEqual(self.read(), ("not needed", 0))

    def test_the_next_token_is_tried_when_one_is_refused(self):
        self.saved()
        rows = [
            {"contact_type": "alliance", "contact_id": FOE, "standing": 5.0},
            {"contact_type": "character", "contact_id": 9, "standing": 5.0},
        ]
        self.assertEqual(
            self.read(EsiResponse(403), EsiResponse(200, rows)), ("read", 2)
        )
        self.assertEqual(
            IntelContactList.objects.get().standings, {f"alliance:{FOE}": 5.0}
        )

    def test_the_executor_corporation_reads_first_and_only_with_the_scope(
        self,
    ):
        EveAlliance.objects.create(
            alliance_id=ALLIANCE, name="Us", executor_corporation_id=20
        )
        scope, _ = Scope.objects.get_or_create(name=agreements.CONTACTS_SCOPE)
        for number, corporation_id, alliance_id, scoped in (
            (1, 10, ALLIANCE, True),
            (2, 20, ALLIANCE, True),
            (3, 20, ALLIANCE, False),
            (4, 20, FOE, True),
        ):
            token = Token.objects.create(character_id=number)
            if scoped:
                token.scopes.add(scope)
            EveCharacter.objects.create(
                character_id=number,
                character_name=f"P{number}",
                corporation_id=corporation_id,
                alliance_id=alliance_id,
                token=token,
            )
        # pylint: disable-next=protected-access
        self.assertEqual(agreements._contact_readers(), [2, 1])

    def test_a_corporations_alliance_is_read_with_the_contacts(self):
        corporation = IntelEntity.objects.create(
            kind="corporation", eve_id=98000001, name="Foe Holding"
        )
        self.saved()
        IntelRecord.objects.get().parties.add(corporation)
        with patch.object(agreements, "EsiClient") as client:
            client.return_value.get_corporation.return_value = EsiResponse(
                200, {"alliance_id": FOE}
            )
            # pylint: disable-next=protected-access
            found = agreements._alliances_of(IntelRecord.objects.all())
        self.assertEqual(found, {"98000001": FOE})

    def test_a_failure_keeps_what_was_read(self):
        self.saved()
        self.contacts(alliance_99000001=5.0)
        self.assertEqual(self.read(EsiResponse(502)), ("failed", 1))
        self.assertIsNone(self.warning())
        self.assertEqual(self.read(readers=()), ("no token", 0))

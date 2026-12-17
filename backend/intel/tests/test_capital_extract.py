from unittest.mock import patch

from django.test import TestCase
from eveuniverse.models import EveCategory, EveGroup, EveType

from intel.capitals import extract
from intel.models import CapitalPilot, CapitalSighting

TARGET = 99000001
DREAD, FRIGATE = 19720, 587


def mail(killmail_id, attackers, victim):
    return {
        "killmail_id": killmail_id,
        "killmail_time": "2026-11-30T22:23:38Z",
        "attackers": attackers,
        "victim": victim,
    }


def pilot(character_id, ship, alliance=TARGET):
    return {
        "character_id": character_id,
        "ship_type_id": ship,
        "alliance_id": alliance,
        "corporation_id": 98000001,
    }


def groups(type_ids):
    return {t: 485 for t in type_ids if t == DREAD}


@patch.object(extract, "capital_groups", side_effect=groups)
class RecordMailsTests(TestCase):
    def test_records_attacker_and_victim_of_the_target(self, _):
        added = extract.record_mails(
            [mail(1, [pilot(11, DREAD)], pilot(12, DREAD))],
            alliance_id=TARGET,
        )
        self.assertEqual(added, 2)
        self.assertTrue(
            CapitalSighting.objects.get(pilot__character_id=12).is_loss
        )
        self.assertEqual(
            CapitalPilot.objects.get(character_id=11).alliance_id, TARGET
        )

    def test_ignores_other_alliances_subcaps_and_npcs(self, _):
        npc = {"ship_type_id": DREAD, "alliance_id": TARGET}
        extract.record_mails(
            [
                mail(
                    1,
                    [pilot(11, FRIGATE), pilot(13, DREAD, alliance=5), npc],
                    pilot(12, FRIGATE),
                )
            ],
            alliance_id=TARGET,
        )
        self.assertEqual(CapitalPilot.objects.count(), 0)

    def test_reading_a_mail_again_adds_nothing(self, _):
        mails = [mail(1, [pilot(11, DREAD)], pilot(12, FRIGATE))]
        extract.record_mails(mails, alliance_id=TARGET)
        self.assertEqual(extract.record_mails(mails, alliance_id=TARGET), 0)
        self.assertEqual(CapitalSighting.objects.count(), 1)

    def test_sums_up_each_pilot(self, _):
        extract.record_mails(
            [mail(1, [pilot(11, DREAD)], {})], alliance_id=TARGET
        )
        row = CapitalPilot.objects.get(character_id=11)
        self.assertEqual((row.hull_groups, row.time_zone), ([485], "EU"))
        self.assertIsNotNone(row.last_capital_at)

    def test_character_filter_keeps_only_that_pilot(self, _):
        extract.record_mails(
            [mail(1, [pilot(11, DREAD, 5), pilot(14, DREAD, 5)], {})],
            character_id=11,
        )
        self.assertEqual(
            list(CapitalPilot.objects.values_list("character_id", flat=True)),
            [11],
        )


@patch.object(extract, "live_esi_allowed", return_value=True)
class UnknownShipTests(TestCase):
    def test_a_ship_esi_cannot_give_is_skipped(self, _):
        EveType.objects.create(
            id=DREAD,
            name="Revelation",
            published=True,
            eve_group=EveGroup.objects.create(
                id=485,
                name="Dreadnought",
                published=True,
                eve_category=EveCategory.objects.create(
                    id=6, name="Ship", published=True
                ),
            ),
        )
        with patch.object(
            EveType.objects, "get_or_create_esi", side_effect=OSError("ESI")
        ):
            added = extract.record_mails(
                [mail(1, [pilot(11, DREAD)], pilot(12, FRIGATE))],
                alliance_id=TARGET,
            )
        self.assertEqual(added, 1)

"""What a group probably owns, from its kills: reading them, and the rules."""

from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from intel.capitals.zkill import ZkillRejected, ZkillThrottled
from intel.models import (
    IntelEntity,
    IntelGroupKillmail,
    IntelGroupRead,
    IntelRecord,
    IntelReport,
    IntelStanding,
)
from intel.standings import evidence, kills
from structures.models import EveStructure, EveStructureTimer

FOE, RIVAL, OTHER = 99000001, 99000002, 99000003
HUOLA, KOURMONEN, JITA = 30003067, 30003068, 30000142
DRILL, OFFICE, SKYHOOK, CAPSULE = 81826, 2233, 81080, 670
RIFTER, SLASHER = 587, 585
MOON, PLANET, STATION = 40190001, 40190002, 60004594


class Answer:
    def __init__(self, data):
        self.data = data

    def success(self):
        return self.data is not None

    def results(self):
        return self.data


class EvidenceTestCase(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.foe = self.group(FOE, "Order of the Hollow Crown")
        self.pages = {}
        self.asked = []
        self.held = None
        for target, fake in (
            ("intel.standings.kills.fetch_page", self.fetch),
            ("intel.standings.evidence.names_for", lambda ids: {}),
            ("intel.standings.evidence._moon", lambda _: "Huola VII - Moon 4"),
            (
                "intel.standings.evidence._planet",
                lambda at: f"Huola {'I' * (at - PLANET + 1)}",
            ),
            (
                "intel.standings.evidence.resolve_location_name",
                lambda _: "Huola VI - Lamp Works",
            ),
            (
                "intel.standings.evidence.EsiClient.get_sovereignty_systems",
                lambda _: Answer(self.held),
            ),
        ):
            patcher = patch(target, fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def group(self, eve_id, name, kind="alliance"):
        entity = IntelEntity.objects.create(
            kind=kind, eve_id=eve_id, name=name
        )
        IntelStanding.objects.create(entity=entity, standing="enemy")
        return entity

    def fetch(self, path):
        self.asked.append(path)
        answer = self.pages.get(path, [])
        if isinstance(answer, Exception):
            raise answer
        return answer

    def mail(self, number, ago, victim, attackers, **extra):
        return {
            "killmail_id": number,
            "killmail_time": (self.now - ago).isoformat(),
            "solar_system_id": HUOLA,
            "victim": victim,
            "attackers": attackers,
            "zkb": {"locationID": extra.get("location", MOON)},
        }

    def row(self, ago, ship=RIFTER, *, lost=True, pilot=None, **fields):
        self.number = getattr(self, "number", 0) + 1
        fields.setdefault("entity", self.foe)
        fields.setdefault("solar_system_id", HUOLA)
        flown = fields.pop("flown", ship)
        return IntelGroupKillmail.objects.create(
            killmail_id=self.number,
            lost=lost,
            killed_at=self.now - ago,
            victim_type_id=ship,
            pilots=[[pilot, flown]] if pilot else [],
            **fields,
        )

    def work_out(self, entity=None):
        read, _ = IntelGroupRead.objects.get_or_create(
            entity=entity or self.foe
        )
        evidence.work_out(read, evidence.Shared())
        read.save()
        return {f["key"]: f for f in read.findings}


class ReadingTestCase(EvidenceTestCase):
    def test_reads_back_until_the_kills_are_too_old(self):
        them = {"alliance_id": FOE, "character_id": 1, "ship_type_id": RIFTER}
        rival = {"alliance_id": RIVAL, "ship_type_id": OFFICE}
        day = timedelta(days=1)
        self.pages = {
            f"kills/allianceID/{FOE}/page/1": [
                self.mail(1, day, rival, [them])
            ],
            f"kills/allianceID/{FOE}/page/2": [
                self.mail(2, 60 * day, rival, [them])
            ],
            f"losses/allianceID/{FOE}/groupID/4744/page/1": [
                self.mail(
                    3,
                    90 * day,
                    {"alliance_id": FOE, "ship_type_id": DRILL},
                    [{"alliance_id": RIVAL, "final_blow": True}],
                )
            ],
        }
        self.assertEqual(kills.run(), {"read": 1, "failed": 0})
        self.assertNotIn(f"kills/allianceID/{FOE}/page/3", self.asked)
        read = IntelGroupRead.objects.get(entity=self.foe)
        self.assertEqual(
            read.fights_in, [{"system_id": HUOLA, "name": "Huola", "kills": 1}]
        )
        office = IntelGroupKillmail.objects.get(killmail_id=1)
        self.assertTrue(office.led)
        self.assertEqual(office.other_id, RIVAL)
        self.assertEqual(office.pilots, [[1, RIFTER]])
        # Structures are kept for longer than ships.
        self.assertTrue(IntelGroupKillmail.objects.filter(pk=3).exists())
        self.assertEqual(
            {f["key"] for f in read.findings},
            {f"drill:{MOON}", f"offices:{HUOLA}"},
        )

        self.asked = []
        self.assertEqual(kills.run(), {"read": 0, "failed": 0})
        self.assertEqual(self.asked, [], "Read once a day, not every run")

        IntelGroupRead.objects.update(
            tried_at=self.now - timedelta(hours=25),
            read_at=self.now - timedelta(hours=25),
        )
        kills.run()
        self.assertFalse(
            [path for path in self.asked if "groupID" in path],
            "Old structure losses are read the first time only",
        )

    def test_says_how_far_back_a_busy_group_was_read(self):
        them = {"alliance_id": FOE, "character_id": 1, "ship_type_id": RIFTER}
        victim = {"alliance_id": RIVAL, "ship_type_id": SLASHER}
        with patch.object(kills, "MAX_FEED_PAGES", 1):
            self.pages[f"kills/allianceID/{FOE}/page/1"] = [
                self.mail(1, timedelta(days=3), victim, [them])
            ]
            kills.run()
        read = IntelGroupRead.objects.get(entity=self.foe)
        self.assertEqual((self.now - read.covered_from).days, 3)

    def test_led_only_with_the_most_pilots(self):
        def attacker(alliance):
            return {"alliance_id": alliance, "character_id": 5}

        mail = self.mail(
            1,
            timedelta(days=1),
            {"alliance_id": OTHER, "ship_type_id": OFFICE},
            [attacker(FOE), attacker(RIVAL), attacker(RIVAL)],
        )
        # pylint: disable=protected-access
        self.assertFalse(kills._row(self.foe, mail, False).led)
        self.assertIsNone(kills._row(self.foe, mail, True))

    def test_one_refusal_goes_on_and_throttling_stops(self):
        self.group(RIVAL, "Rivals")
        first = f"losses/allianceID/{FOE}/page/1"
        self.pages = {first: ZkillRejected("no")}
        self.assertEqual(kills.run(), {"read": 1, "failed": 1})
        self.assertIsNone(IntelGroupRead.objects.get(entity=self.foe).read_at)
        self.assertEqual(kills.due_groups(), [], "Not again within the hour")
        IntelGroupRead.objects.update(tried_at=self.now - timedelta(hours=2))
        self.assertEqual(kills.due_groups(), [self.foe])

        IntelGroupRead.objects.all().delete()
        self.pages = {first: ZkillThrottled("stop")}
        self.assertEqual(kills.run(), {"read": 0, "failed": 1})

    def test_a_group_without_a_standing_is_read_for_a_week(self):
        self.foe.standing.delete()
        self.assertEqual(kills.due_groups(), [])
        kills.want(self.foe)
        self.assertEqual(kills.run()["read"], 1)
        self.row(timedelta(days=1))
        IntelGroupRead.objects.update(wanted_at=self.now - timedelta(days=8))
        self.asked = []
        kills.run()
        self.assertFalse(IntelGroupKillmail.objects.exists())
        self.assertFalse(IntelGroupRead.objects.exists())
        self.assertEqual(self.asked, [])


class RulesTestCase(EvidenceTestCase):
    def test_twice_on_one_moon_is_surer_than_once(self):
        self.row(timedelta(days=80), DRILL, location_id=MOON)
        self.row(timedelta(days=20), DRILL, location_id=MOON)
        self.row(timedelta(days=5), DRILL, location_id=MOON + 5)
        self.row(timedelta(days=5), SKYHOOK, location_id=PLANET)
        found = self.work_out()
        twice, once = found[f"drill:{MOON}"], found[f"drill:{MOON + 5}"]
        self.assertGreater(twice["score"], once["score"])
        self.assertEqual(len(twice["proof"]), 2)
        self.assertEqual(twice["place"], "VII, moon 4")
        self.assertEqual(found[f"skyhook:{PLANET}"]["reason"], "skyhook_lost")

    def test_the_last_winner_takes_a_customs_office(self):
        won = {"lost": False, "led": True}
        self.row(timedelta(days=9), OFFICE, location_id=PLANET, **won)
        self.row(timedelta(days=9), OFFICE, location_id=PLANET + 1, **won)
        self.row(timedelta(days=2), OFFICE, location_id=PLANET + 1)
        self.row(timedelta(days=2), OFFICE, location_id=PLANET + 2, lost=False)
        offices = self.work_out()[f"offices:{HUOLA}"]
        self.assertEqual([p["place"] for p in offices["proof"]], ["I"])

    def die(self, days, location, *, pilots=6, **fields):
        # At noon, so that a run near midnight counts the same days.
        noon = self.now.replace(hour=12, minute=0) - self.now
        for day in days:
            for pilot in range(pilots):
                self.row(
                    timedelta(days=day, minutes=pilot) - noon,
                    pilot=100 + pilot,
                    location_id=location,
                    **fields,
                )

    def test_deaths_at_one_station_week_after_week(self):
        self.die((1, 5, 9, 16, 20), STATION)
        self.die((1, 5, 9, 16, 20), 50_001_000, solar_system_id=KOURMONEN)
        self.die((1, 5, 9, 16, 20), 60003760, solar_system_id=JITA)
        found = self.work_out()
        self.assertEqual(set(found), {f"staging:{HUOLA}"}, "No gates or hubs")
        staging = found[f"staging:{HUOLA}"]
        self.assertEqual((staging["pilots"], staging["days"]), (6, 5))
        self.assertEqual(staging["place"], "VI - Lamp Works")

    def test_one_bad_week_is_not_a_staging(self):
        self.die((1, 2, 3, 4, 5), STATION)
        self.assertEqual(self.work_out(), {})

    def test_a_spot_where_everyone_dies_is_left_out(self):
        self.die((1, 5, 9, 16, 20), STATION)
        for number in range(3):
            other = self.group(99000100 + number, f"Group {number}")
            self.die((1,), STATION, entity=other)
        self.assertEqual(self.work_out(), {})

    def test_deaths_near_a_moon_count_where_they_have_a_structure(self):
        self.die((1, 5, 9, 16, 20), MOON)
        self.assertEqual(self.work_out(), {})
        record = IntelRecord.objects.create(
            entity=self.foe,
            kind="structure",
            audience="diplomats",
            solar_system_id=HUOLA,
            type_id=35833,
        )
        self.assertEqual(self.work_out(), {}, "Only Diplomats know of it")
        record.audience = "fleet_commanders"
        record.save()
        staging = self.work_out()[f"staging:{HUOLA}"]
        self.assertEqual(staging["place"], "Their Fortizar")

    def test_they_live_in_a_fortizar_not_in_a_drill(self):
        self.die((1, 5, 9, 16, 20), MOON)
        for type_id in (OFFICE, DRILL):
            IntelRecord.objects.create(
                entity=self.foe,
                kind="structure",
                audience="alliance",
                solar_system_id=HUOLA,
                type_id=type_id,
            )
        self.assertEqual(self.work_out(), {})
        IntelRecord.objects.filter(type_id=OFFICE).update(type_id=35833)
        staging = self.work_out()[f"staging:{HUOLA}"]
        self.assertEqual(staging["place"], "Their Fortizar")

    def test_fights_count_only_the_days_that_were_read(self):
        self.row(timedelta(days=1), lost=False)
        self.row(timedelta(days=9), lost=False)
        IntelGroupRead.objects.create(
            entity=self.foe, covered_from=self.now - timedelta(days=3)
        )
        self.work_out()
        read = IntelGroupRead.objects.get()
        self.assertEqual([s["kills"] for s in read.fights_in], [1])

    def reship(self, day, pilot, minutes, flown):
        at = timedelta(days=day)
        self.row(at, RIFTER, pilot=pilot)
        self.row(
            at - timedelta(minutes=minutes),
            SLASHER,
            lost=False,
            pilot=pilot,
            flown=flown,
        )

    def test_a_new_ship_within_25_minutes_means_a_cache(self):
        for pilot in range(1, 7):
            self.reship(pilot, pilot, 8, SLASHER)
        cache = self.work_out()[f"cache:{HUOLA}"]
        self.assertEqual((cache["pilots"], cache["days"]), (6, 6))

    def test_what_is_not_a_new_ship(self):
        for pilot in range(1, 7):
            self.reship(pilot, pilot, 8, CAPSULE)
            self.reship(pilot, 10 + pilot, 5, RIFTER)
            self.reship(pilot, 20 + pilot, 26, SLASHER)
        self.assertEqual(self.work_out(), {})

    def timer(self, **fields):
        return EveStructureTimer.objects.create(
            **{
                "name": "Huola - Lamp Room",
                "state": "armor",
                "type": "fortizar",
                "timer": self.now - timedelta(days=3),
                "system_name": "Huola",
                **fields,
            }
        )

    def test_the_timer_board(self):
        self.timer(alliance_name="Rivals")
        self.assertEqual(self.work_out(), {})
        self.timer(alliance_name=self.foe.name.upper())
        (found,) = self.work_out().values()
        self.assertEqual(
            (found["reason"], found["type_id"], found["place"]),
            ("timer_owner", 35833, "Lamp Room"),
        )

    def test_a_timer_with_no_owner_that_they_turned_up_for(self):
        self.timer()
        for pilot in range(1, 8):
            self.row(timedelta(days=3, minutes=20), pilot=pilot, lost=False)
        self.assertEqual(self.work_out(), {})
        self.row(timedelta(days=3, minutes=-20), pilot=9)
        (found,) = self.work_out().values()
        self.assertEqual(found["reason"], "timer_defended")
        self.assertEqual(found["pilots"], 8)

    def test_a_timer_on_a_hidden_structure_is_left_out(self):
        structure = EveStructure.objects.create(
            id=1,
            name="Huola - Lamp Room",
            type_id=35833,
            type_name="Fortizar",
            system_id=HUOLA,
            system_name="Huola",
            visibility=EveStructure.VISIBILITY_PRIVATE,
        )
        self.timer(alliance_name=self.foe.name, structure=structure)
        self.assertEqual(self.work_out(), {})

    def test_a_dscan_with_their_name_on_a_structure(self):
        IntelReport.objects.create(
            kind="dscan",
            solar_system_id=HUOLA,
            system_name="Huola",
            reporter_name="Tovi Karsk",
            raw="35832\tHuola - Hollow Crown forward base\tAstrahus\t12 km\n"
            "35833\tHuola - The Order of Ice\tFortizar\t12 km\n"
            "587\tHollow Crown\tRifter\t12 km",
        )
        (found,) = self.work_out().values()
        self.assertEqual(found["place"], "Hollow Crown forward base")
        self.assertEqual(found["who"], "Tovi Karsk")

    def test_whose_name_is_on_it(self):
        for structure, group, ours in (
            ("Ice Room", "Ice", False),
            ("Lantern Room", "Lantern", True),
            ("of the end", "Order of the Dawn", False),
            ("The Few HQ", "The Few", True),
            ("anything", "...", False),
        ):
            with self.subTest(structure, group=group):
                self.assertEqual(evidence.names_group(structure, group), ours)

    def test_a_bridge_where_they_hold_the_system_and_fight(self):
        def claim(system_id, owner):
            return {"solar_system_id": system_id, "claim": owner}

        self.held = {
            "solar_systems": [
                claim(HUOLA, {"alliance": {"alliance_id": FOE}}),
                claim(KOURMONEN, {"alliance": {"alliance_id": FOE}}),
                claim(JITA, {"unclaimed": True}),
            ]
        }
        self.row(timedelta(days=1), pilot=1)
        self.assertEqual(set(self.work_out()), {f"bridge:{HUOLA}"})

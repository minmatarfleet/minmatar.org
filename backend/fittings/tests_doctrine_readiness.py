"""Where each doctrine is flown from and whether a pilot is ready for it
(GET /api/doctrines/board and /api/doctrines/{id}/readiness)."""

from datetime import timedelta

from django.core.cache import cache
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers
from applications.l3arn import L3ARN_CORPORATION_NAME
from campaigns.tests.helpers import make_campaign, make_coordinator
from capabilities.models import (
    CharacterFittingReadiness,
    FittingRequirementSet,
)
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSyncState,
    EveCorporation,
    EveLocation,
)
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from groups.helpers.feature_access import clear_feature_cache
from market.models import EveMarketContract
from structures.tests.test_stagings import make_location

BOARD = "/api/doctrines/board"
HOME, FORWARD, JITA = 1, 2, 60003760


class DoctrineReadinessTestCase(TestCase):
    """Guardians and Osprey-like hulls in one doctrine flown from home, and
    a pilot the site has read today."""

    def setUp(self):
        super().setUp()
        cache.clear()
        clear_feature_cache()
        self.client = Client()
        self.home = make_location(
            HOME, "Amamake - Keep", "Amamake - Keep", staging_active=True
        )
        self.doctrine = self.make_doctrine("Napocs", self.home)
        self.guardian = self.add_ship(self.doctrine, "Guardian", 11987)
        self.heretic = self.add_ship(self.doctrine, "Heretic", 22452)
        self.pilot = self.make_character(9001, "Flyer")

    # -- setting up ---------------------------------------------------------

    def make_doctrine(self, name, *locations):
        doctrine = EveDoctrine.objects.create(
            name=name, type="strategic", description=""
        )
        doctrine.locations.set(locations)
        return doctrine

    def add_ship(self, doctrine, name, ship_id, role="primary"):
        fitting = EveFitting.objects.create(
            name=f"[FL33T] {name}",
            ship_id=ship_id,
            description="",
            eft_format=f"[{name}, [FL33T] {name}]",
        )
        EveDoctrineFitting.objects.create(
            doctrine=doctrine, fitting=fitting, role=role
        )
        return fitting

    def make_character(self, character_id, name, seen=("assets", "skills")):
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=self.user
        )
        for section in seen:
            EveCharacterSyncState.objects.create(
                character=character,
                section=section,
                next_due_at=timezone.now(),
                synced_at=timezone.now() - timedelta(hours=3),
            )
        return character

    def rate(
        self, fitting, *, ready, strategic=True, core=0, hard=0, character=None
    ):
        rules, _ = FittingRequirementSet.objects.get_or_create(
            fitting=fitting,
            defaults={
                "sde_build": 1,
                "rules_version": 1,
                "input_key": f"k{fitting.pk}",
                "capability": "dps",
                "strategic": strategic,
            },
        )
        CharacterFittingReadiness.objects.create(
            character=character or self.pilot,
            fitting=fitting,
            requirement_set=rules,
            unlocked=True,
            doctrine_ready=ready,
            days_to_core=core,
            days_to_hard=hard,
        )

    def park(self, ship_id, location_id, name="", character=None):
        EveCharacterAsset.objects.create(
            type_id=ship_id,
            type_name="Ship",
            location_id=location_id,
            location_name=name,
            character=character or self.pilot,
        )

    def sell(self, fitting, location, **fields):
        fields.setdefault("status", "outstanding")
        EveMarketContract.objects.create(
            id=700 + EveMarketContract.objects.count(),
            title=fitting.name,
            price=1,
            issuer_external_id=1,
            location=location,
            fitting=fitting,
            **fields,
        )

    def make_academy(self):
        EveCorporation.objects.create(
            corporation_id=98000001, name=L3ARN_CORPORATION_NAME
        )
        self.pilot.corporation_id = 98000001
        self.pilot.save()
        set_primary_character(self.user, self.pilot)

    # -- asking -------------------------------------------------------------

    def readiness(self, doctrine=None):
        response = self.client.get(
            f"/api/doctrines/{(doctrine or self.doctrine).pk}/readiness",
            **auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def board(self, signed_in=True):
        cache.clear()
        headers = auth_headers(self.user) if signed_in else {}
        response = self.client.get(BOARD, **headers)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["places"]

    def listed(self, signed_in=True):
        """[(kind, name, [doctrine ids])]"""
        return [
            (
                place["kind"],
                place["name"],
                [row["doctrine_id"] for row in place["doctrines"]],
            )
            for place in self.board(signed_in)
        ]

    def state(self, doctrine=None):
        """What the list says, which must be what the page says."""
        states = {
            row["doctrine_id"]: row["ready"]
            for place in self.board()
            for row in place["doctrines"]
        }
        doctrine = doctrine or self.doctrine
        ready = states[doctrine.pk]
        self.assertEqual(ready, self.readiness(doctrine)["ready"])
        return ready


class ReadyTests(DoctrineReadinessTestCase):
    def test_a_ship_they_can_fly_where_it_is_flown_is_ready(self):
        self.rate(self.guardian, ready=True)
        self.park(11987, HOME)
        self.assertIs(self.state(), True)
        body = self.readiness()
        self.assertEqual(body["ready_fitting_ids"], [self.guardian.pk])
        self.assertIsNone(body["gap"])

    def test_one_character_can_hold_the_ship_another_flies(self):
        alt = self.make_character(9002, "Hauler")
        self.rate(self.guardian, ready=True)
        self.park(11987, HOME, character=alt)
        self.assertIs(self.state(), True)

    def test_the_wrong_hull_there_is_not_ready(self):
        self.rate(self.guardian, ready=True)
        self.rate(self.heretic, ready=False, core=4)
        self.park(22452, HOME)
        self.assertIs(self.state(), False)
        gap = self.readiness()["gap"]
        self.assertEqual(gap["kind"], "no_ship")
        self.assertEqual(gap["fitting_ids"], [self.guardian.pk])
        self.assertTrue(gap["owns_other"])

    def test_either_place_of_a_doctrine_counts(self):
        forward = make_location(
            FORWARD, "Forward", "Forward", deployment_active=True
        )
        self.doctrine.locations.add(forward)
        self.rate(self.guardian, ready=True)
        self.park(11987, HOME)
        self.assertIs(self.state(), True)

    def test_capitals_and_alts_do_not_count(self):
        self.rate(self.heretic, ready=False)
        for role, ship_id in (("capitals", 19720), ("alts", 11969)):
            fitting = self.add_ship(self.doctrine, role, ship_id, role)
            self.rate(fitting, ready=True)
            self.park(ship_id, HOME)
        self.assertIs(self.state(), False)

    def test_academy_ships_count_for_academy_pilots_only(self):
        self.rate(self.heretic, ready=False)
        rifter = self.add_ship(self.doctrine, "Rifter", 587, "secondary")
        self.rate(rifter, ready=True)
        self.park(587, HOME)
        self.assertIs(self.state(), False)
        self.assertFalse(self.readiness()["academy"])
        self.make_academy()
        self.assertIs(self.state(), True)
        self.assertTrue(self.readiness()["academy"])

    def test_a_doctrine_with_no_place_is_flown_from_anywhere(self):
        self.doctrine.locations.clear()
        self.rate(self.guardian, ready=True)
        self.park(11987, JITA)
        self.assertIs(self.state(), True)


class UnknownTests(DoctrineReadinessTestCase):
    """The site says nothing rather than "Not ready"."""

    def assert_unknown(self):
        self.assertIsNone(self.state())
        body = self.readiness()
        self.assertIsNone(body["gap"])
        self.assertEqual(body["away"], [])

    def test_no_characters(self):
        self.pilot.delete()
        self.assert_unknown()

    def test_never_rated(self):
        self.park(11987, HOME)
        self.assert_unknown()

    def test_ships_not_seen(self):
        self.rate(self.guardian, ready=True)
        EveCharacterSyncState.objects.filter(section="assets").delete()
        self.assert_unknown()

    def test_last_seen_long_ago(self):
        self.rate(self.guardian, ready=True)
        EveCharacterSyncState.objects.update(
            synced_at=timezone.now() - timedelta(days=8)
        )
        self.assert_unknown()

    def test_the_main_is_the_one_that_must_be_seen(self):
        main = self.make_character(9002, "Main", seen=("skills",))
        self.rate(self.guardian, ready=True)
        set_primary_character(self.user, main)
        self.assert_unknown()

    def test_an_alt_not_seen_lately_is_left_out(self):
        set_primary_character(self.user, self.pilot)
        alt = self.make_character(9003, "Lost alt", seen=())
        self.rate(self.guardian, ready=False, core=5)
        self.rate(self.guardian, ready=True, character=alt)
        self.park(11987, HOME)
        self.park(22452, JITA, "Jita IV - Moon 4", character=alt)
        body = self.readiness()
        self.assertIs(self.state(), False)
        self.assertEqual(body["gap"]["kind"], "skills")
        self.assertEqual(body["away"], [])

    def test_a_doctrine_without_a_ship_that_counts(self):
        EveDoctrineFitting.objects.update(role="secondary")
        self.rate(self.guardian, ready=True)
        self.assert_unknown()

    def test_a_new_doctrine_nobody_is_rated_for_yet(self):
        self.rate(self.guardian, ready=True)
        new = self.make_doctrine("New", self.home)
        self.add_ship(new, "Sabre", 22456)
        self.assertIsNone(self.state(new))


class GapTests(DoctrineReadinessTestCase):
    def test_ships_somewhere_else_come_first(self):
        self.rate(self.guardian, ready=True)
        self.rate(self.heretic, ready=True)
        self.park(11987, JITA, "Jita IV - Moon 4 - Caldari Navy")
        self.park(22452, JITA, "Jita IV - Moon 4 - Caldari Navy")
        self.sell(self.guardian, self.home)
        body = self.readiness()
        self.assertEqual(body["gap"]["kind"], "elsewhere")
        self.assertEqual(
            body["gap"]["fitting_ids"], [self.guardian.pk, self.heretic.pk]
        )
        self.assertEqual(body["gap"]["from_name"], "Jita IV")
        self.assertEqual(body["to_name"], "Amamake")
        self.assertEqual(body["to_location_id"], HOME)
        self.assertEqual(
            body["away"],
            [
                {"fitting_id": self.guardian.pk, "from_name": "Jita IV"},
                {"fitting_id": self.heretic.pk, "from_name": "Jita IV"},
            ],
        )

    def test_a_place_without_a_name_is_not_named(self):
        self.rate(self.guardian, ready=True)
        self.park(11987, 1044, "Unknown Location - 1044")
        gap = self.readiness()["gap"]
        self.assertEqual(gap["kind"], "elsewhere")
        self.assertIsNone(gap["from_name"])

    def test_no_ship_and_one_on_contract(self):
        self.rate(self.guardian, ready=True)
        self.rate(self.heretic, ready=True)
        self.sell(self.heretic, self.home)
        gap = self.readiness()["gap"]
        self.assertEqual(gap["kind"], "no_ship")
        self.assertTrue(gap["on_contract"])
        self.assertEqual(gap["fitting_ids"], [self.heretic.pk])
        self.assertFalse(gap["owns_other"])

    def test_contracts_for_ships_they_cannot_fly_do_not_count(self):
        self.rate(self.guardian, ready=True)
        self.rate(self.heretic, ready=False, core=30)
        self.sell(self.heretic, self.home)
        self.sell(self.guardian, self.home, status="finished")
        gap = self.readiness()["gap"]
        self.assertFalse(gap["on_contract"])
        self.assertEqual(gap["fitting_ids"], [self.guardian.pk])

    def test_a_deployed_doctrine_on_contract_at_home(self):
        self.doctrine.locations.set(
            [
                make_location(
                    FORWARD, "Forward", "Forward", deployment_active=True
                )
            ]
        )
        self.rate(self.guardian, ready=True)
        self.sell(self.guardian, self.home)
        self.assertTrue(self.readiness()["gap"]["on_contract"])

    def test_skills_name_the_closest_ship_they_own(self):
        osprey = self.add_ship(self.doctrine, "Osprey", 620)
        self.rate(self.guardian, ready=False, core=40, hard=40)
        self.rate(self.heretic, ready=False, core=1)
        self.rate(osprey, ready=False, core=7.2, hard=2)
        self.park(11987, HOME)
        self.park(620, HOME)
        gap = self.readiness()["gap"]
        self.assertEqual(gap["kind"], "skills")
        self.assertEqual(gap["fitting_ids"], [osprey.pk])
        self.assertEqual(gap["days"], 8)

    def test_a_non_strategic_fit_counts_the_required_skills(self):
        self.rate(
            self.guardian, ready=False, strategic=False, core=40, hard=0.1
        )
        self.park(11987, HOME)
        self.assertEqual(self.readiness()["gap"]["days"], 1)

    def test_with_nothing_to_fly_yet_the_closest_ship_is_named(self):
        self.rate(self.guardian, ready=False, core=30)
        self.rate(self.heretic, ready=False, core=4)
        self.assertEqual(
            self.readiness()["gap"]["fitting_ids"], [self.heretic.pk]
        )
        for ship in (self.guardian, self.heretic):
            self.sell(ship, self.home)
        gap = self.readiness()["gap"]
        self.assertEqual(gap["kind"], "no_ship")
        self.assertEqual(gap["fitting_ids"], [self.heretic.pk])

    def test_missing_doctrine_and_signed_out(self):
        url = "/api/doctrines/999999/readiness"
        self.assertEqual(
            self.client.get(url, **auth_headers(self.user)).status_code, 404
        )
        self.assertEqual(self.client.get(url).status_code, 401)


class PlacesTests(DoctrineReadinessTestCase):
    def setUp(self):
        super().setUp()
        self.campaign = make_campaign()
        self.forward = make_location(
            FORWARD,
            "Forward Base",
            "Forward",
            deployment_active=True,
            deployment_campaign=self.campaign,
        )
        self.away = self.make_doctrine("Sacs", self.forward)
        self.both = self.make_doctrine("Typhoons", self.home, self.forward)

    def _join(self):
        make_coordinator(self.campaign, self.user)

    def test_a_doctrine_is_under_every_place_it_is_flown_from(self):
        self._join()
        nowhere = self.make_doctrine("Loose")
        other = self.make_doctrine(
            "Far", make_location(FORWARD + 1, "Far Base", "Far")
        )
        self.assertEqual(
            self.listed(),
            [
                ("deployed", "Forward", [self.away.pk, self.both.pk]),
                (
                    "home",
                    "Amamake",
                    [self.doctrine.pk, self.both.pk, nowhere.pk, other.pk],
                ),
            ],
        )

    def test_the_deployment_has_no_name_for_everyone_else(self):
        for signed_in in (True, False):
            self.assertEqual(
                self.listed(signed_in),
                [
                    ("deployed", None, [self.away.pk, self.both.pk]),
                    ("home", "Amamake", [self.doctrine.pk, self.both.pk]),
                ],
            )

    def test_signed_out_has_no_state(self):
        self.assertEqual(
            {
                row["ready"]
                for place in self.board(signed_in=False)
                for row in place["doctrines"]
            },
            {None},
        )

    def test_an_undisclosed_campaign_is_not_given_away(self):
        self.campaign.undisclosed = True
        self.campaign.save()
        self.assertEqual(
            self.listed(),
            [
                (
                    "home",
                    "Amamake",
                    [self.doctrine.pk, self.away.pk, self.both.pk],
                ),
            ],
        )

    def test_a_hidden_deployment_without_a_campaign_is_not_given_away(self):
        self.forward.deployment_campaign = None
        self.forward.audience = EveLocation.AUDIENCE_ALLIANCE
        self.forward.save()
        for signed_in in (True, False):
            self.assertEqual(
                self.listed(signed_in),
                [
                    (
                        "home",
                        "Amamake",
                        [self.doctrine.pk, self.away.pk, self.both.pk],
                    ),
                ],
            )

    def location_ids(self, doctrine, signed_in=True):
        """What the list and the doctrine itself say, which must agree."""
        headers = auth_headers(self.user) if signed_in else {}
        listed = self.client.get("/api/doctrines/", **headers).json()
        one = self.client.get(
            f"/api/doctrines/{doctrine.pk}", **headers
        ).json()
        row = next(row for row in listed if row["id"] == doctrine.pk)
        self.assertEqual(row["location_ids"], one["location_ids"])
        return sorted(one["location_ids"])

    def test_a_campaigns_deployment_is_left_out_of_the_locations(self):
        for signed_in in (True, False):
            self.assertEqual(self.location_ids(self.away, signed_in), [])
            self.assertEqual(self.location_ids(self.both, signed_in), [HOME])

    def test_the_campaigns_members_get_the_deployments_location(self):
        self._join()
        self.assertEqual(self.location_ids(self.away), [FORWARD])
        self.assertEqual(self.location_ids(self.both), [HOME, FORWARD])
        self.assertEqual(self.location_ids(self.both, False), [HOME])

    def test_an_alliance_location_is_left_out_for_everyone_else(self):
        self.forward.deployment_active = False
        self.forward.deployment_campaign = None
        self.forward.audience = EveLocation.AUDIENCE_ALLIANCE
        self.forward.save()
        for signed_in in (True, False):
            self.assertEqual(self.location_ids(self.both, signed_in), [HOME])

    def test_a_stale_sign_in_still_gets_the_public_doctrines(self):
        for path in ("/api/doctrines/", f"/api/doctrines/{self.both.pk}"):
            response = self.client.get(
                path, HTTP_AUTHORIZATION="Bearer expired"
            )
            self.assertEqual(response.status_code, 200)

    def test_the_page_does_not_name_a_hidden_deployment_either(self):
        self.add_ship(self.away, "Sacrilege", 12019)
        sacrilege = self.add_ship(self.both, "Typhoon", 644)
        self.rate(sacrilege, ready=True)
        self.park(644, JITA, "Jita IV - Moon 4")
        for doctrine in (self.away, self.both):
            body = self.readiness(doctrine)
            self.assertIsNone(body["to_name"])
            self.assertIsNone(body["to_location_id"])
            self.assertNotIn("Forward", str(body))
        self._join()
        self.assertEqual(self.readiness(self.both)["to_name"], "Forward")

    def test_each_deployment_is_a_place(self):
        self._join()
        second = make_location(
            FORWARD + 2, "Second Base", "Second", deployment_active=True
        )
        self.both.locations.add(second)
        self.assertEqual(
            self.listed(),
            [
                ("deployed", "Forward", [self.away.pk, self.both.pk]),
                ("deployed", "Second", [self.both.pk]),
                ("home", "Amamake", [self.doctrine.pk, self.both.pk]),
            ],
        )

    def test_an_unnamed_deployment_beside_a_named_one(self):
        """Not the campaign's member: one place has a name, the other none."""
        second = make_location(
            FORWARD + 2, "Second Base", "Second", deployment_active=True
        )
        self.both.locations.add(second)
        self.assertEqual(
            self.listed(),
            [
                ("deployed", "Second", [self.both.pk]),
                ("deployed", None, [self.away.pk, self.both.pk]),
                ("home", "Amamake", [self.doctrine.pk, self.both.pk]),
            ],
        )

    def test_nothing_deployed_is_one_place(self):
        self.forward.deployment_active = False
        self.forward.save()
        self.assertEqual(
            self.listed(),
            [
                (
                    "home",
                    "Amamake",
                    [self.doctrine.pk, self.away.pk, self.both.pk],
                )
            ],
        )

    def test_more_doctrines_in_the_list_cost_no_more_queries(self):
        self.client.get("/api/doctrines/")
        with CaptureQueriesContext(connection) as few:
            self.client.get("/api/doctrines/")
        for index in range(5):
            self.make_doctrine(f"More {index}", self.home, self.forward)
        with CaptureQueriesContext(connection) as many:
            self.client.get("/api/doctrines/")
        self.assertEqual(len(few), len(many))

    def test_more_doctrines_cost_no_more_queries(self):
        self.rate(self.guardian, ready=True)
        self.board()
        with CaptureQueriesContext(connection) as few:
            self.board()
        for index in range(5):
            doctrine = self.make_doctrine(f"More {index}", self.home)
            self.add_ship(doctrine, f"Hull {index}", 30000 + index)
        with CaptureQueriesContext(connection) as many:
            self.board()
        self.assertEqual(len(few), len(many))

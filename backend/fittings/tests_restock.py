"""What is kept of the ships at a deployment, and the task that says what
they are short of (fittings.helpers.deployed_ships and .restock)."""

from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from campaigns.models import CampaignEnlistment
from campaigns.tests.helpers import make_campaign
from eveonline.client import EsiResponse
from eveonline.helpers.characters import update_character_assets
from eveonline.models import EveCharacter, EveCharacterSyncState
from fittings.helpers.deployed_ships import store_deployed_ships
from fittings.helpers.restock import _is_sibling, ships_to_restock
from fittings.models import (
    DeployedShip,
    EveDoctrine,
    EveDoctrineFitting,
    EveFitting,
)
from structures.tests.test_stagings import make_location
from taskboard import services, sync
from taskboard.models import Task, Weight
from taskboard.rules import RULES
from taskboard.tests.test_tasks import make_pilot

HOME, FORWARD = 60000001, 60000002
ONEIROS, GUARDIAN = 11989, 11987
MWD, OTHER_MWD, SMALL_MWD, DCU, TRIMARK, BOOSTER = 101, 102, 103, 104, 105, 106
PASTE, DRONE, SCRIPT, PLATE, WEB = 201, 202, 203, 107, 108
DEPOT = 204

EFT = """[Oneiros, [FL33T] 50mn Oneiros]

Damage Control II
1600mm Steel Plates II

50MN Cold-Gas Enduring Microwarpdrive
Sensor Booster II, ECCM Script

Medium Trimark Armor Pump II
Medium Trimark Armor Pump II


Medium Armor Maintenance Bot I x5

Nanite Repair Paste x50
ECCM Script x1
Mobile Depot x1
Stasis Webifier II x4
"""


class RestockTestCase(TestCase):
    """Oneiroses flown from home and from a deployment."""

    def setUp(self):
        super().setUp()
        cache.clear()
        module, charge, drone, deployable = (
            EveCategory.objects.create(id=pk, name=name, published=True)
            for pk, name in (
                (7, "Module"),
                (8, "Charge"),
                (18, "Drone"),
                (22, "Deployable"),
            )
        )
        # Everything else is a module.
        others = {
            8: ("Nanite Repair Paste", charge),
            9: ("Logistic Drone", drone),
            10: ("Sensor Booster Script", charge),
            11: ("Mobile Depot", deployable),
        }
        self.groups = {}
        for type_id, name, group in (
            (ONEIROS, "Oneiros", 1),
            (GUARDIAN, "Guardian", 1),
            (MWD, "50MN Cold-Gas Enduring Microwarpdrive", 2),
            (OTHER_MWD, "50MN Quad LiF Restrained Microwarpdrive", 2),
            (SMALL_MWD, "5MN Quad LiF Restrained Microwarpdrive", 2),
            (DCU, "Damage Control II", 3),
            (TRIMARK, "Medium Trimark Armor Pump II", 4),
            (BOOSTER, "Sensor Booster II", 5),
            (PLATE, "1600mm Steel Plates II", 6),
            (WEB, "Stasis Webifier II", 7),
            (PASTE, "Nanite Repair Paste", 8),
            (DRONE, "Medium Armor Maintenance Bot I", 9),
            (SCRIPT, "ECCM Script", 10),
            (DEPOT, "Mobile Depot", 11),
        ):
            if group not in self.groups:
                group_name, category = others.get(
                    group, (f"Group {group}", module)
                )
                self.groups[group] = EveGroup.objects.create(
                    id=group,
                    name=group_name,
                    published=True,
                    eve_category=category,
                )
            EveType.objects.create(
                id=type_id,
                name=name,
                published=True,
                eve_group=self.groups[group],
            )
        self.home = make_location(
            HOME, "Amamake - Keep", "Amamake", staging_active=True
        )
        self.forward = make_location(
            FORWARD, "Assah VI - Paragon", "Assah", deployment_active=True
        )
        self.doctrine = EveDoctrine.objects.create(
            name="Sacs", type="strategic", description=""
        )
        self.doctrine.locations.set([self.home, self.forward])
        self.fitting = EveFitting.objects.create(
            name="[FL33T] 50mn Oneiros",
            ship_id=ONEIROS,
            eft_format=EFT,
            description="",
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=self.fitting, role="support"
        )
        self.user = make_pilot("Kaleb", 9001)
        self.pilot = EveCharacter.objects.get(character_id=9001)
        self.assets_read(self.pilot)

    # -- setting up ---------------------------------------------------------

    def assets_read(self, character, ago=timedelta()):
        EveCharacterSyncState.objects.update_or_create(
            character=character,
            section="assets",
            defaults={
                "synced_at": timezone.now() - ago,
                "next_due_at": timezone.now(),
            },
        )

    def ship(self, item_id, changes=None, location=FORWARD, **fields):
        """ESI assets of an Oneiros with everything, less ``changes``:
        {type: units}, where 0 leaves the type out."""
        aboard = {
            DCU: 1,
            PLATE: 1,
            MWD: 1,
            BOOSTER: 1,
            TRIMARK: 2,
            DRONE: 5,
            PASTE: 50,
            SCRIPT: 1,
            **(changes or {}),
        }
        hull = {
            "item_id": item_id,
            "type_id": ONEIROS,
            "location_id": location,
            "location_flag": "Hangar",
            "location_type": "station",
            "is_singleton": True,
            "quantity": 1,
            **fields,
        }
        return [hull] + [
            {
                "item_id": item_id * 1000 + index,
                "type_id": type_id,
                "location_id": item_id,
                "location_flag": "Cargo",
                "location_type": "item",
                "is_singleton": False,
                "quantity": units,
            }
            for index, (type_id, units) in enumerate(aboard.items())
            if units
        ]

    def task(self, *ships, character=None) -> Task | None:
        """The pilot's open task once these ships are read."""
        store_deployed_ships(
            character or self.pilot, [row for ship in ships for row in ship]
        )
        sync.sync_rule(RULES["restock_ships"])
        return Task.objects.filter(
            rule="restock_ships", status=Task.STATUS_OPEN
        ).first()

    # -- the task -----------------------------------------------------------

    def test_missing_paste_opens_a_suggestion_that_closes_once_restocked(self):
        task = self.task(self.ship(1, {PASTE: 0}))
        self.assertEqual(task.user, self.user)
        self.assertEqual(task.weight, Weight.SUGGESTION)
        self.assertEqual(task.title, "Restock your Oneiros in Assah")
        self.assertEqual(task.detail, "Bring 50 Nanite Repair Paste")
        self.assertEqual(task.body, "Oneiros (Kaleb): 50 Nanite Repair Paste")
        self.assertIsNone(self.task(self.ship(1)))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_DONE)

    def test_many_ships_are_one_task_with_one_shopping_list(self):
        alt = EveCharacter.objects.create(
            character_id=9002, character_name="Alt", user=self.user
        )
        self.assets_read(alt)
        store_deployed_ships(alt, self.ship(9, {DCU: 0}))
        task = self.task(
            self.ship(1, {PASTE: 0}), self.ship(2, {PASTE: 0}), self.ship(3)
        )
        self.assertEqual(Task.objects.filter(rule="restock_ships").count(), 1)
        self.assertEqual(task.title, "Restock 3 ships in Assah")
        self.assertEqual(
            task.detail, "Bring 1 Damage Control II, 100 Nanite Repair Paste"
        )
        self.assertEqual(
            task.body,
            "Oneiros (Alt): 1 Damage Control II\n"
            "2 × Oneiros (Kaleb): 50 Nanite Repair Paste each",
        )

    def test_a_changed_list_refreshes_the_open_task(self):
        self.task(self.ship(1, {PASTE: 0}))
        task = self.task(self.ship(1, {DRONE: 0}))
        self.assertIn("5 Medium Armor Maintenance Bot I", task.body)

    # -- what counts as short -----------------------------------------------

    def test_cargo_is_short_only_below_half(self):
        self.assertIsNone(self.task(self.ship(1, {PASTE: 25})))
        self.assertEqual(
            self.task(self.ship(1, {PASTE: 24})).detail,
            "Bring 26 Nanite Repair Paste",
        )

    def test_spare_refit_gear_is_never_asked_for(self):
        # The fit carries a script, a depot and four webs; none is aboard.
        self.assertIsNone(self.task(self.ship(1, {SCRIPT: 0})))
        self.assertEqual(
            self.task(self.ship(1, {SCRIPT: 0, BOOSTER: 0, PASTE: 0})).detail,
            "Bring 1 Sensor Booster II, 50 Nanite Repair Paste",
        )

    def test_a_sibling_module_counts_but_another_size_does_not(self):
        self.assertIsNone(self.task(self.ship(1, {MWD: 0, OTHER_MWD: 1})))
        self.assertEqual(
            self.task(self.ship(1, {MWD: 0, SMALL_MWD: 1})).detail,
            "Bring 1 50MN Cold-Gas Enduring Microwarpdrive",
        )

    def test_somebodys_own_fit_and_an_empty_hull_are_left_alone(self):
        own = {MWD: 0, DCU: 0, BOOSTER: 0, WEB: 3, PASTE: 0}
        self.assertIsNone(self.task(self.ship(1, own)))
        self.assertIsNone(self.task(self.ship(1)[:1]))

    def test_siblings_are_the_same_kind_and_size(self):
        def sibling(wanted, other, category=8, group="Charge"):
            shared = EveGroup(
                id=900,
                name=group,
                eve_category=EveCategory(id=category, name="Any"),
            )
            return _is_sibling(
                EveType(id=901, name=wanted, eve_group=shared),
                EveType(id=902, name=other, eve_group=shared),
            )

        self.assertTrue(sibling("EMP M", "Republic Fleet EMP M"))
        self.assertFalse(sibling("EMP S", "EMP M"))
        self.assertFalse(
            sibling("Republic Fleet EMP M", "Republic Fleet Fusion M")
        )
        self.assertFalse(
            sibling("Optimal Range Script", "Tracking Speed Script")
        )
        self.assertFalse(sibling("Cap Booster 400", "Navy Cap Booster 800"))
        self.assertTrue(sibling("Warrior II", "Warrior I", category=18))
        self.assertFalse(
            sibling(
                "Medium Armor Maintenance Bot I",
                "Medium Shield Maintenance Bot I",
                category=18,
            )
        )
        self.assertFalse(
            sibling(
                "Medium Core Defense Field Extender I",
                "Medium Core Defense Field Purger I",
                category=7,
                group="Rig Shield",
            )
        )

    def test_a_tie_goes_to_the_exact_modules_then_the_cargo(self):
        for name, old, new in (
            ("Meta", "Cold-Gas Enduring", "Quad LiF Restrained"),
            ("Drones", "Bot I x5", "Bot I x50"),
        ):
            fit = EveFitting.objects.create(
                name=name,
                ship_id=ONEIROS,
                eft_format=EFT.replace(old, new)
                .replace("50mn Oneiros", name)
                .replace("Paste x50", "Paste x500"),
                description="",
            )
            EveDoctrineFitting.objects.create(
                doctrine=self.doctrine, fitting=fit, role="support"
            )
        # Full for the first fit; the others want ten times the paste.
        self.assertIsNone(self.task(self.ship(1)))
        self.assertEqual(
            self.task(self.ship(1, {MWD: 0, OTHER_MWD: 1})).detail,
            "Bring 450 Nanite Repair Paste",
        )

    def test_the_closest_of_two_fits_is_used(self):
        web = EveFitting.objects.create(
            name="[FL33T] Web Oneiros",
            ship_id=ONEIROS,
            eft_format=EFT.replace("Damage Control II", "Stasis Webifier II")
            .replace("x50", "x500")
            .replace("50mn Oneiros", "Web Oneiros"),
            description="",
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=web, role="support"
        )
        self.assertIsNone(self.task(self.ship(1)))
        self.assertEqual(
            self.task(self.ship(1, {DCU: 0, WEB: 1})).detail,
            "Bring 450 Nanite Repair Paste",
        )

    def test_more_ships_take_no_more_queries(self):
        def queries(*ships):
            store_deployed_ships(self.pilot, sum(ships, []))
            cache.clear()
            with CaptureQueriesContext(
                connection,
            ) as context:
                self.assertTrue(ships_to_restock())
            return len(context)

        queries(self.ship(1, {PASTE: 0}))  # warms the feature cache
        one = queries(self.ship(1, {PASTE: 0}))
        many = queries(*(self.ship(n, {PASTE: 0}) for n in range(1, 9)))
        self.assertEqual(one, many)

    # -- which ships --------------------------------------------------------

    def test_only_assembled_doctrine_hulls_at_a_deployment_are_kept(self):
        kept = store_deployed_ships(
            self.pilot,
            self.ship(1)
            + self.ship(2, location=HOME)
            + self.ship(3, type_id=GUARDIAN)
            + self.ship(4, is_singleton=False, quantity=20)[:1],
        )
        self.assertEqual(kept, 1)
        self.assertEqual(DeployedShip.objects.get().item_id, 1)

    def test_the_asset_sync_keeps_them(self):
        with patch(
            "eveonline.helpers.characters.update.EsiClient"
        ) as client, patch(
            "eveonline.helpers.characters.update.create_character_assets",
            return_value=(0, 0, 0),
        ):
            client.return_value.get_character_assets.return_value = (
                EsiResponse(response_code=200, data=self.ship(1))
            )
            update_character_assets(self.pilot.character_id)
        self.assertEqual(DeployedShip.objects.get().ship_id, ONEIROS)

    def test_containers_count_and_a_ship_in_the_ship_bay_does_not(self):
        rows = self.ship(1, {PASTE: 0})
        box = {**rows[1], "item_id": 50, "type_id": WEB}
        carried = {**box, "item_id": 60, "location_flag": "ShipHangar"}
        store_deployed_ships(
            self.pilot,
            rows
            + [
                {
                    **carried,
                    "item_id": 70,
                    "location_flag": "FrigateEscapeBay",
                },
                box,
                {**box, "item_id": 51, "type_id": PASTE, "location_id": 50},
                carried,
                {**box, "item_id": 61, "type_id": SCRIPT, "location_id": 60},
            ],
        )
        contents = DeployedShip.objects.get().contents
        self.assertEqual(contents[str(PASTE)], 1)
        self.assertEqual(contents[str(WEB)], 1)
        self.assertEqual(contents[str(SCRIPT)], 1)

    def test_an_unchanged_ship_is_not_written_again(self):
        store_deployed_ships(self.pilot, self.ship(1))
        before = DeployedShip.objects.get().pk
        store_deployed_ships(self.pilot, self.ship(1))
        self.assertEqual(DeployedShip.objects.get().pk, before)

    def test_old_assets_say_nothing(self):
        self.assets_read(self.pilot, ago=timedelta(days=8))
        self.assertIsNone(self.task(self.ship(1, {PASTE: 0})))

    def test_the_task_closes_when_the_deployment_ends(self):
        self.assertIsNotNone(self.task(self.ship(1, {PASTE: 0})))
        self.forward.deployment_active = False
        self.forward.save()
        cache.clear()
        sync.sync_rule(RULES["restock_ships"])
        self.assertFalse(Task.objects.filter(status="open").exists())

    def test_not_now_holds_until_the_next_campaign(self):
        task = self.task(self.ship(1, {PASTE: 0}))
        services.not_now(self.user, task)
        self.assertIsNone(self.task(self.ship(1, {DRONE: 0})))
        self.forward.deployment_campaign = make_campaign(status="active")
        self.forward.save()
        CampaignEnlistment.objects.create(
            campaign=self.forward.deployment_campaign,
            user=self.user,
            status="active",
        )
        cache.clear()
        self.assertIsNotNone(self.task(self.ship(1, {DRONE: 0})))

    def test_a_campaigns_deployment_is_only_named_to_who_may_see_it(self):
        campaign = make_campaign(status="active")
        self.forward.deployment_campaign = campaign
        self.forward.save()
        cache.clear()
        self.assertIsNone(self.task(self.ship(1, {PASTE: 0})))
        CampaignEnlistment.objects.create(
            campaign=campaign, user=self.user, status="active"
        )
        self.assertIsNotNone(self.task(self.ship(1, {PASTE: 0})))

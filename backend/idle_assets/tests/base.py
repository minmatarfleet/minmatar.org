"""Pilots, places and ships for the idle assets tests."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db.models import signals
from django.test import Client
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveConstellation,
    EveGroup,
    EveRegion,
    EveSolarSystem,
    EveStation,
    EveType,
)

from app.test import TestCase
from app.testing import auth_headers
from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSyncState,
    EveCorporation,
    EveLocation,
    EvePlayer,
)
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from fleets.models import (
    EveFleet,
    EveFleetInstance,
    EveFleetInstanceMember,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncFeatures,
)
from groups.models import AffiliationType, PilotFeature, UserAffiliation
from idle_assets.helpers.hull_use import refresh_hull_uses

BASE = "/api/idle-assets"
MILLION = 1_000_000
AMAMAKE, HEK, DAL = 30002537, 30002053, 30002526
FREIGHTER = 20185
KEEPSTAR = 1_022_167_642_188
HEK_STATION, DAL_STATION = 60_005_686, 60_004_588
TYPHOON, DRAKE, REVELATION, AEON, IBIS = 644, 24698, 19720, 23919, 601
# A made-up id: a lancer dreadnought, which is a group of its own.
LANCER = 77000
LASER, OGRE = 3057, 2446
FLEET_ALLIANCE = sorted(FL33T_MEMBER_ALLIANCE_IDS)[0]
OUTSIDE_ALLIANCE = 1

PRICES = {
    TYPHOON: 200 * MILLION,
    DRAKE: 50 * MILLION,
    REVELATION: 3000 * MILLION,
    AEON: 30_000 * MILLION,
    IBIS: 1,
    FREIGHTER: 1500 * MILLION,
    LASER: 4 * MILLION,
    OGRE: MILLION,
}


class IdleAssetsBase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.client = Client()
        self.next_id = 1000
        self._universe()
        for where in (
            "helpers.overview",
            "helpers.items",
            "helpers.others",
            "helpers.exports",
            "endpoints.export_rows",
        ):
            patcher = patch(
                f"idle_assets.{where}.get_prices_by_type_id",
                side_effect=lambda ids: {
                    i: PRICES[i] for i in ids if i in PRICES
                },
            )
            patcher.start()
            self.addCleanup(patcher.stop)
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        self.alliance = AffiliationType.objects.create(
            name="Alliance",
            priority=10,
            group=Group.objects.create(name="Alliance Group"),
        )
        SyncFeatures().handle()
        self.testers = Group.objects.create(name="Assets testers")
        PilotFeature.objects.get(code="idle_assets.view").auth_groups.add(
            self.testers
        )
        clear_feature_cache()
        for alliance_id in (FLEET_ALLIANCE, OUTSIDE_ALLIANCE):
            EveAlliance.objects.create(
                alliance_id=alliance_id,
                name=str(alliance_id),
                ticker=str(alliance_id)[:5],
            )
        self.corporation = self.make_corporation(501)
        self.pilot = self.make_pilot("Mira Tash", 101)

    def _universe(self):
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        modules = EveCategory.objects.create(
            id=7, name="Module", published=True
        )
        for type_id, name, group_id, parent in (
            (TYPHOON, "Typhoon", 27, category),
            (DRAKE, "Drake", 419, category),
            (REVELATION, "Revelation", 485, category),
            (LANCER, "Valravn", 4594, category),
            (AEON, "Aeon", 659, category),
            (IBIS, "Ibis", 237, category),
            (FREIGHTER, "Charon", 513, category),
            (LASER, "Mega Pulse Laser II", 53, modules),
            (OGRE, "Ogre II", 100, modules),
        ):
            group, _ = EveGroup.objects.get_or_create(
                id=group_id,
                defaults={
                    "name": name,
                    "published": True,
                    "eve_category": parent,
                },
            )
            EveType.objects.create(
                id=type_id,
                name=name,
                published=True,
                eve_group=group,
                volume=500_000,
                packaged_volume=50_000,
            )
        region = EveRegion.objects.create(id=10000030, name="Heimatar")
        constellation = EveConstellation.objects.create(
            id=20000367, name="Hed", eve_region=region
        )
        for system_id, name, security in (
            (AMAMAKE, "Amamake", 0.4),
            (HEK, "Hek", 0.5),
            (DAL, "Dal", 0.4),
        ):
            EveSolarSystem.objects.create(
                id=system_id,
                name=name,
                eve_constellation=constellation,
                security_status=security,
            )
        for station_id, system_id, name in (
            (HEK_STATION, HEK, "Hek VIII - Moon 12 - Boundless Creation"),
            (DAL_STATION, DAL, "Dal VI - Moon 1 - Brutor Tribe Bureau"),
        ):
            EveStation.objects.create(
                id=station_id,
                name=name,
                eve_type_id=TYPHOON,
                eve_solar_system_id=system_id,
                max_dockable_ship_volume=1,
                office_rental_cost=1,
                reprocessing_efficiency=0.5,
                reprocessing_stations_take=0.05,
            )
        self.staging = EveLocation.objects.create(
            location_id=KEEPSTAR,
            location_name="Amamake - Test Keepstar",
            solar_system_id=AMAMAKE,
            solar_system_name="Amamake",
            short_name="Amamake",
            is_structure=True,
            staging_active=True,
        )

    def make_corporation(self, corporation_id, alliance_id=FLEET_ALLIANCE):
        return EveCorporation.objects.create(
            corporation_id=corporation_id,
            name=f"Corporation {corporation_id}",
            alliance=EveAlliance.objects.get(alliance_id=alliance_id),
        )

    def make_pilot(
        self, name, character_id, corporation=None, listed=True, **extra
    ):
        user = User.objects.create(username=name, **extra)
        UserAffiliation.objects.create(user=user, affiliation=self.alliance)
        corporation = corporation or self.corporation
        character = EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            corporation_id=corporation.corporation_id,
            alliance_id=corporation.alliance.alliance_id,
            user=user,
        )
        EvePlayer.objects.update_or_create(
            user=user,
            defaults={"primary_character": character, "nickname": name},
        )
        EveCharacterSyncState.objects.create(
            character=character,
            section="assets",
            next_due_at=timezone.now(),
            synced_at=timezone.now(),
        )
        if listed:
            user.groups.add(self.testers)
        return user

    def own(self, user, type_id, location_id, count=1, **extra):
        rows = []
        for _ in range(count):
            self.next_id += 1
            rows.append(
                EveCharacterAsset.objects.create(
                    character=user.evecharacter_set.first(),
                    type_id=type_id,
                    type_name=EveType.objects.get(id=type_id).name,
                    location_id=location_id,
                    location_name="x",
                    root_location_id=location_id,
                    item_id=self.next_id,
                    **extra,
                )
            )
        return rows

    def flew(self, user, type_id, days_ago):
        fleet = EveFleet.objects.create(
            description="x",
            type="strategic",
            start_time=timezone.now(),
            created_by=user,
        )
        self.next_id += 1
        instance = EveFleetInstance.objects.create(
            id=self.next_id, eve_fleet=fleet
        )
        character = user.evecharacter_set.first()
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character.character_id,
            character_name=character.character_name,
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=type_id,
            ship_name="x",
            solar_system_id=AMAMAKE,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )
        at = timezone.now() - timedelta(days=days_ago)
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            join_time=at, last_seen_at=at
        )
        return member

    def ships(self, tab, user, by="ship", key=TYPHOON, **extra):
        """The rows inside one group."""
        query = "".join(f"&{name}={value}" for name, value in extra.items())
        page = self.read(f"/{tab}/ships?by={by}&key={key}{query}", user)
        return page["ships"]

    def refresh(self):
        """What the task does every few hours."""
        refresh_hull_uses()

    def doctrine(self, type_id, *locations, name="Doctrine"):
        fitting = EveFitting.objects.create(
            name=f"[TEST] {name}",
            ship_id=type_id,
            description="x",
            eft_format=f"[{EveType.objects.get(id=type_id).name}, x]",
        )
        doctrine = EveDoctrine.objects.create(
            name=name, type="strategic", description="x"
        )
        doctrine.locations.set(locations)
        EveDoctrineFitting.objects.create(
            doctrine=doctrine, fitting=fitting, role="primary"
        )
        return doctrine

    @staticmethod
    def headers(user):
        return auth_headers(user)

    def call(self, method, path, user, data=None):
        return getattr(self.client, method)(
            f"{BASE}{path}",
            data=data,
            content_type="application/json",
            **(auth_headers(user) if user else {}),
        )

    def read(self, path, user):
        response = self.call("get", path, user)
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

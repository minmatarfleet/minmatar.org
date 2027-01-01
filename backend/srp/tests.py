from datetime import datetime, timedelta, timezone as dt_timezone
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from celery.exceptions import Retry
from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db.models import signals
from django.test import Client
from django.utils import timezone

from eveuniverse.models import EveType, EveGroup, EveCategory

from app.test import TestCase

from eveonline.client import EsiResponse
from eveonline.models import EveCharacter
from eveonline.helpers.characters import set_primary_character
from combatlog.models import CombatLog
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember
from fleets.tests import (
    disconnect_fleet_signals,
    setup_fleet_reference_data,
    make_test_fleet,
)
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)
from onboarding.seed import ensure_onboarding_programs
from fittings.models import EveFittingPod
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
)
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import AffiliationType, UserAffiliation
from srp.models import (
    EveFleetShipReimbursement,
    PodReimbursementProgram,
    PodReimbursementProgramAmount,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from srp.endpoints.requests.helpers import duplicate_kill
from srp.helpers import KILLMAIL_UNAVAILABLE, get_latest_program_amount
from srp.tasks import send_blocked_decision_mail
from users.helpers import add_user_permission

BASE_URL = "/api/srp"
BASE_URL_V2_REQUESTS = "/api/srp/v2/requests"

KM_CHAR = 634915984
KM_ID = 126008813
KM_HASH = "9c92aa157f138da9b5a64abbd8225893f1b8b5f0"
KM_LINK = f"https://esi.evetech.net/killmails/{KM_ID}/{KM_HASH}/"


def acknowledge_srp_onboarding_for_user(user):
    program = OnboardingProgram.objects.get(pk=OnboardingProgramType.SRP)
    UserOnboardingAcknowledgment.objects.update_or_create(
        user=user,
        program=program,
        defaults={"acknowledged_version": program.version},
    )


def claims_open_on_test_killmails(testcase):
    """The mocked killmails are from April 2025; claim them the day after."""
    clock = patch("srp.claim_window.timezone.now").start()
    clock.return_value = datetime(2025, 4, 3, tzinfo=dt_timezone.utc)
    testcase.addCleanup(patch.stopall)


class SrpRouterTestCase(TestCase):
    """Test cases for the market router."""

    def setUp(self):
        signals.post_save.disconnect(
            sender=Group,
            dispatch_uid="group_post_save",
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through,
            dispatch_uid="user_group_changed",
        )
        # create test client
        self.client = Client()

        super().setUp()
        claims_open_on_test_killmails(self)

        ensure_onboarding_programs()
        acknowledge_srp_onboarding_for_user(self.user)
        alliance_group = Group.objects.create(name="Alliance")
        affiliation = AffiliationType.objects.create(
            name="Alliance",
            group=alliance_group,
            priority=10,
            default=False,
        )
        UserAffiliation.objects.create(user=self.user, affiliation=affiliation)
        self.user.groups.add(alliance_group)
        SyncCommand().handle()
        clear_feature_cache()

        # Setup fleet stuff
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        self.fleet = make_test_fleet("Test fleet", self.user)

    def _ensure_srp_program_for_jaguar_killmails(self):
        """Mocked killmails use ship_type_id 11400 (Jaguar); SRP requires a program row."""
        category, _ = EveCategory.objects.get_or_create(
            id=6, defaults={"name": "Ship", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=32400,
            defaults={
                "name": "Assault Frigate",
                "eve_category": category,
                "published": True,
            },
        )
        jaguar, _ = EveType.objects.update_or_create(
            id=11400,
            defaults={
                "name": "Jaguar",
                "eve_group": group,
                "published": True,
            },
        )
        prog, _ = ShipReimbursementProgram.objects.get_or_create(
            eve_type=jaguar
        )
        if not prog.amounts.exists():
            ShipReimbursementProgramAmount.objects.create(
                program=prog, srp_value=10_000_000
            )

    @patch("srp.helpers.EsiClient")
    def test_basic_srp(self, esi_mock):
        self._ensure_srp_program_for_jaguar_killmails()
        esi = esi_mock.return_value

        fc_char = EveCharacter.objects.create(
            character_id=KM_CHAR,
            character_name="Mr FC",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)

        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": {
                    "character_id": fc_char.character_id,
                    "ship_type_id": 11400,
                },
                "killmail_time": "2025-04-02T11:47:15Z",
            },
        )
        esi.get_eve_type.return_value = EveType(
            id=11400,
            description="Jaguar",
            eve_group=EveGroup(),
        )

        data = {
            "external_killmail_link": KM_LINK,
            "fleet_id": self.fleet.id,
            "is_corp_ship": False,
            "category": "dps",
            "comments": "Testing FTW",
        }
        response = self.client.post(
            f"{BASE_URL}",
            data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual("dps", data["category"])
        self.assertEqual("Testing FTW", data["comments"])

    def _fleet_kill_setup(self, esi_mock, tracked_character_ids):
        """
        A Jaguar killmail for an alt during a tracked fleet instance. The
        main is the primary character; tracked_character_ids are fleet
        members.
        """
        self._ensure_srp_program_for_jaguar_killmails()
        esi = esi_mock.return_value
        main = EveCharacter.objects.create(
            character_id=KM_CHAR + 1,
            character_name="Main",
            user=self.user,
        )
        set_primary_character(self.user, main)
        alt = EveCharacter.objects.create(
            character_id=KM_CHAR,
            character_name="Boxed alt",
            user=self.user,
        )
        kill_time = timezone.datetime(
            2025, 4, 2, 11, 47, 15, tzinfo=dt_timezone.utc
        )
        instance = EveFleetInstance.objects.create(
            id=987654321, eve_fleet=self.fleet
        )
        EveFleetInstance.objects.filter(id=instance.id).update(
            start_time=kill_time - timedelta(hours=1),
            end_time=kill_time + timedelta(hours=1),
        )
        for character_id in tracked_character_ids:
            EveFleetInstanceMember.objects.create(
                eve_fleet_instance=instance,
                character_id=character_id,
                character_name=str(character_id),
                join_time=kill_time - timedelta(minutes=30),
                role="squad_member",
                role_name="Squad Member",
                ship_type_id=11400,
                ship_name="Jaguar",
                solar_system_id=30002537,
                solar_system_name="Amamake",
                squad_id=1,
                wing_id=1,
            )
        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": {
                    "character_id": alt.character_id,
                    "ship_type_id": 11400,
                },
                "killmail_time": "2025-04-02T11:47:15Z",
            },
        )
        esi.get_eve_type.return_value = EveType(
            id=11400, description="Jaguar", eve_group=EveGroup()
        )
        return main, alt

    def _post_fleet_srp(self):
        return self.client.post(
            f"{BASE_URL}",
            {
                "external_killmail_link": KM_LINK,
                "fleet_id": self.fleet.id,
                "is_corp_ship": False,
                "comments": "Primaried first",
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    @patch("srp.helpers.EsiClient")
    def test_untracked_alt_is_accepted_with_warning(self, esi_mock):
        self._fleet_kill_setup(esi_mock, [KM_CHAR + 1])

        response = self._post_fleet_srp()

        self.assertEqual(200, response.status_code, response.content)
        self.assertTrue(response.json()["not_tracked_in_fleet"])
        reimbursement = EveFleetShipReimbursement.objects.get()
        self.assertTrue(reimbursement.not_tracked_in_fleet)

    @patch("srp.helpers.EsiClient")
    def test_tracked_victim_has_no_warning(self, esi_mock):
        self._fleet_kill_setup(esi_mock, [KM_CHAR])

        response = self._post_fleet_srp()

        self.assertEqual(200, response.status_code, response.content)
        self.assertFalse(response.json()["not_tracked_in_fleet"])

    @patch("srp.helpers.EsiClient")
    def test_account_not_in_fleet_is_refused(self, esi_mock):
        self._fleet_kill_setup(esi_mock, [KM_CHAR + 99])

        response = self._post_fleet_srp()

        self.assertEqual(403, response.status_code)
        self.assertIn("Character not in fleet", response.json()["detail"])
        self.assertFalse(EveFleetShipReimbursement.objects.exists())

    @patch("srp.helpers.EsiClient")
    def test_a_loss_long_outside_the_fleets_time_is_refused(self, esi_mock):
        self._fleet_kill_setup(esi_mock, [KM_CHAR])
        instance = EveFleetInstance.objects.get(id=987654321)
        long_before = timezone.datetime(
            2025, 3, 1, 10, 0, 0, tzinfo=dt_timezone.utc
        )
        EveFleetInstance.objects.filter(id=instance.id).update(
            start_time=long_before, end_time=long_before + timedelta(hours=2)
        )

        response = self._post_fleet_srp()

        self.assertEqual(403, response.status_code)
        self.assertIn("outside the fleet", response.json()["detail"])
        self.assertFalse(EveFleetShipReimbursement.objects.exists())

    @patch("srp.helpers.EsiClient")
    def test_a_never_tracked_fleet_files_with_the_warning(self, esi_mock):
        self._fleet_kill_setup(esi_mock, [KM_CHAR])
        EveFleetInstance.objects.filter(id=987654321).delete()

        response = self._post_fleet_srp()

        self.assertEqual(200, response.status_code, response.content)
        self.assertTrue(response.json()["not_tracked_in_fleet"])

    @patch("srp.helpers.EsiClient")
    def test_non_fleet_srp(self, esi_mock):
        self._ensure_srp_program_for_jaguar_killmails()
        esi = esi_mock.return_value

        self.make_superuser()

        fc_char = EveCharacter.objects.create(
            character_id=KM_CHAR,
            character_name="Mr FC",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)

        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": {
                    "character_id": fc_char.character_id,
                    "ship_type_id": 11400,
                },
                "killmail_time": "2025-04-02T11:47:15Z",
            },
        )
        esi.get_eve_type.return_value = EveType(
            id=11400,
            description="Jaguar",
            eve_group=EveGroup(),
        )

        # Create non-fleet SRP request
        data = {
            "external_killmail_link": KM_LINK,
            "is_corp_ship": False,
            "comments": "Primaried first",
        }
        response = self.client.post(
            f"{BASE_URL}",
            data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(200, response.status_code)
        reimbursement = response.json()
        reimbursement_id = reimbursement["id"]
        self.assertIsNotNone(reimbursement_id)
        self.assertIsNone(reimbursement["fleet_id"])
        self.assertEqual("pending", reimbursement["status"])

        # Get all SRP requests
        response = self.client.get(
            f"{BASE_URL}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        reimbursements = response.json()
        self.assertEqual(1, len(reimbursements))
        self.assertEqual(reimbursement_id, reimbursements[0]["id"])

    def test_user_srp(self):
        self.make_superuser()
        fc_char = EveCharacter.objects.create(
            character_id=634915984,
            character_name="Mr FC",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)

        EveFleetShipReimbursement.objects.create(
            user=self.user,
            status="pending",
            killmail_id=1234,
            external_killmail_link="abc",
            character_id=fc_char.character_id,
            character_name=fc_char.character_name,
            primary_character_id=fc_char.character_id,
            primary_character_name=fc_char.character_name,
            amount=1.23,
            ship_name="Rifter",
            ship_type_id=1234567,
        )
        EveFleetShipReimbursement.objects.create(
            status="pending",
            killmail_id=2345,
            external_killmail_link="xyz",
            character_id=fc_char.character_id,
            character_name=fc_char.character_name,
            primary_character_id=fc_char.character_id,
            primary_character_name=fc_char.character_name,
            amount=1.23,
            ship_name="Rifter",
            ship_type_id=1234567,
        )

        response = self.client.get(
            f"{BASE_URL}?user_id={self.user.id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        reimbursements = response.json()
        self.assertEqual(1, len(reimbursements))
        self.assertEqual("abc", reimbursements[0]["external_killmail_link"])

    def test_list_carries_fleet_start_time(self):
        self.make_superuser()
        fc_char = EveCharacter.objects.create(
            character_id=634915986,
            character_name="Mr FC start",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)
        common = {
            "user": self.user,
            "status": "pending",
            "character_id": fc_char.character_id,
            "character_name": fc_char.character_name,
            "primary_character_id": fc_char.character_id,
            "primary_character_name": fc_char.character_name,
            "amount": 100,
            "ship_name": "Rifter",
            "ship_type_id": 1234567,
        }
        EveFleetShipReimbursement.objects.create(
            fleet=self.fleet,
            killmail_id=22340,
            external_killmail_link="fleet",
            **common,
        )
        EveFleetShipReimbursement.objects.create(
            killmail_id=22341,
            external_killmail_link="fleetless",
            **common,
        )

        response = self.client.get(
            f"{BASE_URL}?status=pending",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        by_link = {
            item["external_killmail_link"]: item for item in response.json()
        }
        served = datetime.fromisoformat(
            by_link["fleet"]["fleet_start_time"].replace("Z", "+00:00")
        )
        self.assertLess(
            abs(served - self.fleet.start_time), timedelta(milliseconds=1)
        )
        self.assertIsNone(by_link["fleetless"]["fleet_start_time"])

    def test_v2_requests_list_pagination_and_detail(self):
        self.make_superuser()
        fc_char = EveCharacter.objects.create(
            character_id=634915985,
            character_name="Mr FC v2",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)
        r1 = EveFleetShipReimbursement.objects.create(
            user=self.user,
            status="pending",
            killmail_id=12340,
            external_killmail_link="v2-a",
            character_id=fc_char.character_id,
            character_name=fc_char.character_name,
            primary_character_id=fc_char.character_id,
            primary_character_name=fc_char.character_name,
            amount=100,
            ship_name="Rifter",
            ship_type_id=1234567,
        )
        r2 = EveFleetShipReimbursement.objects.create(
            user=self.user,
            status="approved",
            killmail_id=12341,
            external_killmail_link="v2-b",
            character_id=fc_char.character_id,
            character_name=fc_char.character_name,
            primary_character_id=fc_char.character_id,
            primary_character_name=fc_char.character_name,
            amount=200,
            ship_name="Rifter",
            ship_type_id=1234567,
        )

        list_resp = self.client.get(
            f"{BASE_URL_V2_REQUESTS}?limit=1&offset=0&status=pending",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, list_resp.status_code)
        body = list_resp.json()
        self.assertEqual(1, body["total"])
        self.assertEqual(1, len(body["items"]))
        self.assertEqual(1, body["limit"])
        self.assertEqual(0, body["offset"])
        self.assertEqual(r1.id, body["items"][0]["id"])

        detail_resp = self.client.get(
            f"{BASE_URL_V2_REQUESTS}/{r2.id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, detail_resp.status_code)
        self.assertEqual("v2-b", detail_resp.json()["external_killmail_link"])

    def test_srp_values_from_database(self):
        category, _ = EveCategory.objects.get_or_create(
            id=6,
            defaults={"name": "Ship", "published": True},
        )
        destroyer_group = EveGroup.objects.create(
            id=4200,
            name="Destroyer",
            eve_category=category,
            published=True,
        )
        cruiser_group = EveGroup.objects.create(
            id=4201,
            name="Cruiser",
            eve_category=category,
            published=True,
        )
        thrasher_type = EveType.objects.create(
            id=16242,
            name="Thrasher",
            eve_group=destroyer_group,
            published=True,
        )
        stabber_type = EveType.objects.create(
            id=622,
            name="Stabber",
            eve_group=cruiser_group,
            published=True,
        )

        thrasher_program = ShipReimbursementProgram.objects.create(
            eve_type=thrasher_type
        )
        ShipReimbursementProgramAmount.objects.create(
            program=thrasher_program, srp_value=12000000
        )
        stabber_program = ShipReimbursementProgram.objects.create(
            eve_type=stabber_type
        )
        ShipReimbursementProgramAmount.objects.create(
            program=stabber_program, srp_value=20000000
        )
        self.assertEqual(
            12000000, get_latest_program_amount(thrasher_type).srp_value
        )
        self.assertEqual(
            20000000, get_latest_program_amount(stabber_type).srp_value
        )

    def test_srp_type_id_rule_takes_precedence(self):
        category = EveCategory.objects.create(
            id=7,
            name="Ship",
            published=True,
        )
        dread_group = EveGroup.objects.create(
            id=4300,
            name="Dreadnought",
            eve_category=category,
            published=True,
        )
        revelation_type = EveType.objects.create(
            id=19720,
            name="Revelation",
            eve_group=dread_group,
            published=True,
        )
        phoenix_type = EveType.objects.create(
            id=19726,
            name="Phoenix",
            eve_group=dread_group,
            published=True,
        )

        rev_program = ShipReimbursementProgram.objects.create(
            eve_type=revelation_type
        )
        ShipReimbursementProgramAmount.objects.create(
            program=rev_program, srp_value=3000000000
        )
        phoenix_program = ShipReimbursementProgram.objects.create(
            eve_type=phoenix_type
        )
        ShipReimbursementProgramAmount.objects.create(
            program=phoenix_program, srp_value=2200000000
        )
        self.assertEqual(
            3000000000, get_latest_program_amount(revelation_type).srp_value
        )

    def test_invalid_killmail_link(self):
        data = {
            "external_killmail_link": "This won't work",
            "is_corp_ship": False,
            "category": "dps",
            "comments": "Testing FTW",
        }
        response = self.client.post(
            f"{BASE_URL}",
            data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(400, response.status_code)
        self.assertEqual("Killmail link not valid", response.json()["detail"])

    @patch("srp.helpers.EsiClient")
    def test_rejects_ship_not_in_program(self, esi_mock):
        esi = esi_mock.return_value
        fc_char = EveCharacter.objects.create(
            character_id=KM_CHAR,
            character_name="Mr FC",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)
        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": {
                    "character_id": fc_char.character_id,
                    "ship_type_id": 99999111,
                },
                "killmail_time": "2025-04-02T11:47:15Z",
            },
        )
        esi.get_eve_type.return_value = EveType(
            id=99999111,
            name="Uncovered Hull",
            description="",
            eve_group=EveGroup(),
        )
        response = self.client.post(
            f"{BASE_URL}",
            {
                "external_killmail_link": KM_LINK,
                "fleet_id": self.fleet.id,
                "is_corp_ship": False,
                "comments": "Primaried first",
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(403, response.status_code)
        self.assertIn(
            "not covered",
            response.json()["detail"].lower(),
        )

    def test_post_srp_requires_onboarding_acknowledgment(self):
        UserOnboardingAcknowledgment.objects.filter(user=self.user).delete()
        self._ensure_srp_program_for_jaguar_killmails()
        data = {
            "external_killmail_link": KM_LINK,
            "fleet_id": self.fleet.id,
            "is_corp_ship": False,
            "category": "dps",
            "comments": "blocked",
        }
        response = self.client.post(
            f"{BASE_URL}",
            data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(403, response.status_code)
        self.assertEqual("srp_onboarding_required", response.json()["detail"])

    def test_get_srp_values(self):
        self.make_superuser()

        category = EveCategory.objects.create(
            id=8,
            name="Ship",
            published=True,
        )
        dread_group = EveGroup.objects.create(
            id=4400,
            name="Dreadnought",
            eve_category=category,
            published=True,
        )
        revelation_type = EveType.objects.create(
            id=19720,
            name="Revelation",
            eve_group=dread_group,
            published=True,
        )
        naglfar_type = EveType.objects.create(
            id=19724,
            name="Naglfar",
            eve_group=dread_group,
            published=True,
        )

        rev_program = ShipReimbursementProgram.objects.create(
            eve_type=revelation_type
        )
        ShipReimbursementProgramAmount.objects.create(
            program=rev_program, srp_value=3000000000
        )
        nag_program = ShipReimbursementProgram.objects.create(
            eve_type=naglfar_type
        )
        ShipReimbursementProgramAmount.objects.create(
            program=nag_program, srp_value=2200000000
        )

        response = self.client.get(
            f"{BASE_URL}/programs",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        rows = response.json()
        self.assertEqual(2, len(rows))
        type_names = {row["eve_type"]["name"] for row in rows}
        self.assertEqual({"Revelation", "Naglfar"}, type_names)
        self.assertEqual("Ship", rows[0]["eve_category"]["name"])
        self.assertEqual("Dreadnought", rows[0]["eve_group"]["name"])
        self.assertEqual(4400, rows[0]["eve_group"]["id"])
        self.assertTrue(rows[0]["current_amount"]["srp_value"] > 0)

        history_response = self.client.get(
            f"{BASE_URL}/programs/history",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, history_response.status_code)
        history = history_response.json()
        self.assertEqual(2, len(history))
        rev_rows = [h for h in history if h["program_id"] == rev_program.id]
        self.assertEqual(1, len(rev_rows))
        self.assertEqual(3000000000, rev_rows[0]["srp_value"])

        public_programs = self.client.get(f"{BASE_URL}/programs")
        self.assertEqual(401, public_programs.status_code)
        public_history = self.client.get(f"{BASE_URL}/programs/history")
        self.assertEqual(401, public_history.status_code)

    def test_get_stats_forbidden_without_permission(self):
        denied_user = User.objects.create(username="denied_stats")
        denied_token = jwt.encode(
            {"user_id": denied_user.id},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        for path in ("stats/overview", "stats/history"):
            with self.subTest(path=path):
                response = self.client.get(
                    f"{BASE_URL}/{path}",
                    HTTP_AUTHORIZATION=f"Bearer {denied_token}",
                )
                self.assertEqual(403, response.status_code)

    def test_get_stats_overview_pending_and_average_response_days(self):
        add_user_permission(self.user, "view_evefleetshipreimbursement")
        fc = EveCharacter.objects.create(
            character_id=777001,
            character_name="SRP test",
            user=self.user,
        )
        now = timezone.now()
        EveFleetShipReimbursement.objects.create(
            user=self.user,
            status="pending",
            killmail_id=999000,
            external_killmail_link="https://esi.evetech.net/killmails/999000/abc/",
            character_id=fc.character_id,
            character_name=fc.character_name,
            primary_character_id=fc.character_id,
            primary_character_name=fc.character_name,
            amount=500,
            ship_name="Rifter",
            ship_type_id=123,
        )
        r = EveFleetShipReimbursement.objects.create(
            user=self.user,
            status="approved",
            killmail_id=999001,
            external_killmail_link="https://esi.evetech.net/killmails/999001/abc/",
            character_id=fc.character_id,
            character_name=fc.character_name,
            primary_character_id=fc.character_id,
            primary_character_name=fc.character_name,
            amount=1,
            ship_name="Rifter",
            ship_type_id=123,
            approved_at=now - timedelta(days=5) + timedelta(hours=24),
        )
        EveFleetShipReimbursement.objects.filter(pk=r.pk).update(
            created_at=now - timedelta(days=5),
        )
        response = self.client.get(
            f"{BASE_URL}/stats/overview",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertEqual(1, body["pending_requests"])
        self.assertEqual(500, body["pending_total"])
        self.assertAlmostEqual(1.0, body["average_response_days"], places=3)

    def test_get_stats_history_breakdown(self):
        add_user_permission(self.user, "view_evefleetshipreimbursement")
        fc = EveCharacter.objects.create(
            character_id=777002,
            character_name="SRP hist",
            user=self.user,
        )
        cat, _ = EveCategory.objects.get_or_create(
            id=99001, defaults={"name": "Ship", "published": True}
        )
        g_dread, _ = EveGroup.objects.get_or_create(
            id=99002,
            defaults={
                "name": "Dreadnought",
                "published": True,
                "eve_category": cat,
            },
        )
        g_cruiser, _ = EveGroup.objects.get_or_create(
            id=99003,
            defaults={
                "name": "Cruiser",
                "published": True,
                "eve_category": cat,
            },
        )
        t_rev, _ = EveType.objects.get_or_create(
            id=99004,
            defaults={
                "name": "Revelation",
                "published": True,
                "eve_group": g_dread,
            },
        )
        t_stabber, _ = EveType.objects.get_or_create(
            id=99005,
            defaults={
                "name": "Stabber",
                "published": True,
                "eve_group": g_cruiser,
            },
        )
        now = timezone.now()
        base = {
            "user": self.user,
            "character_id": fc.character_id,
            "character_name": fc.character_name,
            "primary_character_id": fc.character_id,
            "primary_character_name": fc.character_name,
        }
        for i, kw in enumerate(
            (
                {
                    "status": "approved",
                    "amount": 100,
                    "ship_name": "Revelation",
                    "ship_type_id": t_rev.id,
                },
                {
                    "status": "rejected",
                    "amount": 50,
                    "ship_name": "Revelation",
                    "ship_type_id": t_rev.id,
                },
                {
                    "status": "approved",
                    "amount": 200,
                    "ship_name": "Stabber",
                    "ship_type_id": t_stabber.id,
                },
            )
        ):
            r = EveFleetShipReimbursement.objects.create(
                **base,
                killmail_id=880000 + i,
                external_killmail_link=(
                    f"https://esi.evetech.net/killmails/{880000 + i}/a/"
                ),
                **kw,
            )
            EveFleetShipReimbursement.objects.filter(pk=r.pk).update(
                created_at=now - timedelta(days=10),
            )

        response = self.client.get(
            f"{BASE_URL}/stats/history?days=30",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertEqual(3, body["requests"]["total"])
        self.assertEqual(2, body["requests"]["approved"])
        self.assertEqual(1, body["requests"]["rejected"])
        self.assertEqual(350, body["amounts"]["total"])
        self.assertEqual(300, body["amounts"]["approved"])
        self.assertEqual(50, body["amounts"]["rejected"])

        types_by_id = {t["type_id"]: t for t in body["types"]}
        self.assertEqual(150, types_by_id[t_rev.id]["total"])
        self.assertEqual(100, types_by_id[t_rev.id]["approved"])
        self.assertEqual(50, types_by_id[t_rev.id]["rejected"])
        self.assertEqual(200, types_by_id[t_stabber.id]["total"])

        groups_by_id = {g["group_id"]: g for g in body["groups"]}
        self.assertEqual(150, groups_by_id[g_dread.id]["total"])
        self.assertEqual(200, groups_by_id[g_cruiser.id]["total"])

    def test_get_stats_history_invalid_days(self):
        add_user_permission(self.user, "view_evefleetshipreimbursement")
        response = self.client.get(
            f"{BASE_URL}/stats/history?days=7",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(400, response.status_code)

    def test_resolve_killmail_forbidden_without_add_permission(self):
        response = self.client.post(
            f"{BASE_URL}/resolve-killmail",
            {"external_killmail_link": KM_LINK},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(403, response.status_code)

    @patch("srp.helpers.EsiClient")
    def test_resolve_killmail_returns_candidates(self, esi_mock):
        add_user_permission(self.user, "add_evefleetshipreimbursement")
        esi = esi_mock.return_value
        fc_char = EveCharacter.objects.create(
            character_id=KM_CHAR,
            character_name="Mr FC",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)
        kill_time = timezone.now()
        kill_utc = kill_time.astimezone(dt_timezone.utc)
        esi_killmail_time = kill_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        in_window = make_test_fleet("In window", self.user, start=kill_time)
        cancelled = make_test_fleet("Cancelled", self.user, start=kill_time)
        EveFleet.objects.filter(pk=cancelled.pk).update(status="cancelled")
        late_schedule = make_test_fleet(
            "Late schedule",
            self.user,
            start=kill_time + timedelta(days=3),
        )
        fi = EveFleetInstance.objects.create(
            id=8800112233,
            eve_fleet=late_schedule,
        )
        EveFleetInstance.objects.filter(pk=fi.pk).update(
            start_time=kill_time - timedelta(hours=1),
        )

        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": {
                    "character_id": fc_char.character_id,
                    "ship_type_id": 11400,
                },
                "killmail_time": esi_killmail_time,
            },
        )
        esi.get_eve_type.return_value = EveType(
            id=11400,
            name="Jaguar",
            description="Jaguar",
            eve_group=EveGroup(name="ASSAULT_FRIGATE"),
        )

        response = self.client.post(
            f"{BASE_URL}/resolve-killmail",
            {"external_killmail_link": KM_LINK},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual(KM_ID, data["killmail_id"])
        self.assertEqual(fc_char.character_id, data["victim_character_id"])
        self.assertEqual(11400, data["ship_type_id"])
        ids = {c["id"] for c in data["candidate_fleets"]}
        self.assertIn(in_window.id, ids)
        self.assertIn(late_schedule.id, ids)
        self.assertNotIn(cancelled.id, ids)
        in_window_row = next(
            c for c in data["candidate_fleets"] if c["id"] == in_window.id
        )
        fc = in_window_row["fleet_commander"]
        self.assertEqual(fc_char.character_id, fc["character_id"])
        self.assertEqual("Mr FC", fc["character_name"])
        self.assertIn("objective", in_window_row)
        self.assertIn("type", in_window_row)

    @patch("srp.helpers.EsiClient")
    def test_resolve_killmail_candidates_for_historical_kill(self, esi_mock):
        """Old killmails must still match fleets in the ±6h window."""
        add_user_permission(self.user, "add_evefleetshipreimbursement")
        esi = esi_mock.return_value
        fc_char = EveCharacter.objects.create(
            character_id=KM_CHAR,
            character_name="Mr FC",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)
        kill_time = timezone.now() - timedelta(days=400)
        kill_utc = kill_time.astimezone(dt_timezone.utc)
        esi_killmail_time = kill_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        historical = make_test_fleet(
            "Historical fleet", self.user, start=kill_time + timedelta(hours=1)
        )
        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": {
                    "character_id": fc_char.character_id,
                    "ship_type_id": 11400,
                },
                "killmail_time": esi_killmail_time,
            },
        )
        esi.get_eve_type.return_value = EveType(
            id=11400,
            name="Jaguar",
            description="Jaguar",
            eve_group=EveGroup(name="ASSAULT_FRIGATE"),
        )
        response = self.client.post(
            f"{BASE_URL}/resolve-killmail",
            {"external_killmail_link": KM_LINK},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        ids = {c["id"] for c in response.json()["candidate_fleets"]}
        self.assertIn(historical.id, ids)

    def _resolve_candidates_for_kill(self, esi_mock, victim, kill_time):
        esi = esi_mock.return_value
        kill_utc = kill_time.astimezone(dt_timezone.utc)
        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": {
                    "character_id": victim.character_id,
                    "ship_type_id": 11400,
                },
                "killmail_time": kill_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )
        esi.get_eve_type.return_value = EveType(
            id=11400,
            name="Jaguar",
            description="Jaguar",
            eve_group=EveGroup(name="ASSAULT_FRIGATE"),
        )
        response = self.client.post(
            f"{BASE_URL}/resolve-killmail",
            {"external_killmail_link": KM_LINK},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        return response.json()["candidate_fleets"]

    def _fleet_with_instance(self, description, start, instance_id):
        fleet = make_test_fleet(description, self.user, start=start)
        instance = EveFleetInstance.objects.create(
            id=instance_id, eve_fleet=fleet
        )
        EveFleetInstance.objects.filter(pk=instance.pk).update(
            start_time=start, end_time=start + timedelta(hours=2)
        )
        return fleet, instance

    def _track(self, instance, character, kill_time):
        EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character.character_id,
            character_name=character.character_name,
            join_time=kill_time - timedelta(minutes=30),
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=11400,
            ship_name="Jaguar",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )

    @patch("srp.helpers.EsiClient")
    def test_resolve_killmail_lists_the_pilots_fleet_first(self, esi_mock):
        """A later fleet the pilot wasn't in must not be the first card.

        Help ticket: a loss during one fleet was listed after a mining fleet
        that started later; the pilot picked that one and was refused as
        "Character not in fleet".
        """
        add_user_permission(self.user, "add_evefleetshipreimbursement")
        victim = EveCharacter.objects.create(
            character_id=KM_CHAR, character_name="Victim", user=self.user
        )
        set_primary_character(self.user, victim)
        kill_time = timezone.now() - timedelta(days=1)
        flown, flown_instance = self._fleet_with_instance(
            "War fleet", kill_time - timedelta(minutes=100), 8800220001
        )
        later, _ = self._fleet_with_instance(
            "Mining fleet", kill_time + timedelta(minutes=94), 8800220002
        )
        self._track(flown_instance, victim, kill_time)

        candidates = self._resolve_candidates_for_kill(
            esi_mock, victim, kill_time
        )

        self.assertEqual([flown.id, later.id], [c["id"] for c in candidates])
        self.assertTrue(candidates[0]["in_fleet"])
        self.assertFalse(candidates[1]["in_fleet"])

    @patch("srp.helpers.EsiClient")
    def test_resolve_killmail_in_fleet_counts_an_alt(self, esi_mock):
        """A boxed alt lost while the pilot's main was tracked in fleet."""
        add_user_permission(self.user, "add_evefleetshipreimbursement")
        main = EveCharacter.objects.create(
            character_id=KM_CHAR + 1, character_name="Main", user=self.user
        )
        alt = EveCharacter.objects.create(
            character_id=KM_CHAR, character_name="Alt", user=self.user
        )
        set_primary_character(self.user, main)
        kill_time = timezone.now() - timedelta(days=1)
        fleet, instance = self._fleet_with_instance(
            "War fleet", kill_time - timedelta(hours=1), 8800220003
        )
        self._track(instance, main, kill_time)

        candidates = self._resolve_candidates_for_kill(
            esi_mock, alt, kill_time
        )

        row = next(c for c in candidates if c["id"] == fleet.id)
        self.assertTrue(row["in_fleet"])

    @patch("srp.helpers.EsiClient")
    def test_resolve_killmail_untracked_fleets_keep_newest_first(
        self, esi_mock
    ):
        """With no tracked fleet, the order is unchanged: newest first."""
        add_user_permission(self.user, "add_evefleetshipreimbursement")
        victim = EveCharacter.objects.create(
            character_id=KM_CHAR, character_name="Victim", user=self.user
        )
        set_primary_character(self.user, victim)
        kill_time = timezone.now() - timedelta(days=1)
        earlier = make_test_fleet(
            "Earlier", self.user, start=kill_time - timedelta(hours=2)
        )
        newer = make_test_fleet(
            "Newer", self.user, start=kill_time + timedelta(hours=1)
        )

        candidates = self._resolve_candidates_for_kill(
            esi_mock, victim, kill_time
        )

        self.assertEqual([newer.id, earlier.id], [c["id"] for c in candidates])
        self.assertEqual([False, False], [c["in_fleet"] for c in candidates])

    @patch("srp.helpers.EsiClient")
    def test_srp_with_log(self, esi_mock):
        self._ensure_srp_program_for_jaguar_killmails()
        self.make_superuser()
        esi = esi_mock.return_value

        fc_char = EveCharacter.objects.create(
            character_id=KM_CHAR,
            character_name="Mr FC",
            user=self.user,
        )
        set_primary_character(self.user, fc_char)

        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "victim": {
                    "character_id": fc_char.character_id,
                    "ship_type_id": 11400,
                },
                "killmail_time": "2025-04-02T11:47:15Z",
            },
        )
        esi.get_eve_type.return_value = EveType(
            id=11400,
            description="Jaguar",
            eve_group=EveGroup(),
        )

        combat_log = CombatLog.objects.create(created_by=self.user)

        data = {
            "external_killmail_link": KM_LINK,
            "fleet_id": self.fleet.id,
            "is_corp_ship": False,
            "category": "dps",
            "comments": "Testing FTW",
            "combat_log_id": combat_log.id,
        }
        response = self.client.post(
            f"{BASE_URL}",
            data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual("dps", data["category"])
        self.assertEqual("Testing FTW", data["comments"])
        self.assertEqual(combat_log.id, data["combat_log_id"])
        self.assertEqual(
            combat_log.id,
            EveFleetShipReimbursement.objects.get(id=data["id"]).combat_log_id,
        )

    def test_a_combat_log_of_another_pilot_is_refused(self):
        other = User.objects.create(username="someone-else")
        combat_log = CombatLog.objects.create(created_by=other)
        response = self.client.post(
            BASE_URL,
            {
                "external_killmail_link": KM_LINK,
                "fleet_id": self.fleet.id,
                "combat_log_id": combat_log.id,
                "comments": "Primaried first",
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(404, response.status_code)
        self.assertFalse(EveFleetShipReimbursement.objects.exists())

    def test_an_unknown_fleet_is_not_found_not_a_server_error(self):
        response = self.client.post(
            BASE_URL,
            {
                "external_killmail_link": KM_LINK,
                "fleet_id": 987654,
                "comments": "x",
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(404, response.status_code)

    def test_a_private_fleet_the_pilot_cannot_see_is_not_found(self):
        hidden = make_test_fleet("Private", User.objects.create(username="fc"))
        hidden.invite_only = True
        hidden.save()
        response = self.client.post(
            BASE_URL,
            {
                "external_killmail_link": KM_LINK,
                "fleet_id": hidden.id,
                "comments": "x",
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(404, response.status_code)


class SrpWithdrawTestCase(TestCase):
    """Owners may withdraw a pending request, never a decided one."""

    def setUp(self):
        self.client = Client()
        super().setUp()
        claims_open_on_test_killmails(self)
        ensure_onboarding_programs()
        acknowledge_srp_onboarding_for_user(self.user)
        self.assertFalse(can_use_feature(self.user, "srp.process"))

    def _reimbursement(self, status):
        return EveFleetShipReimbursement.objects.create(
            user=self.user,
            status=status,
            killmail_id=KM_ID,
            external_killmail_link=KM_LINK,
            character_id=KM_CHAR,
            character_name="Pilot",
            primary_character_id=KM_CHAR,
            primary_character_name="Pilot",
            amount=10_000_000,
            ship_name="Jaguar",
            ship_type_id=11400,
        )

    def _withdraw(self, reimbursement):
        return self.client.patch(
            f"{BASE_URL}/{reimbursement.id}",
            {"status": "withdrawn"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_owner_can_withdraw_pending_request(self):
        reimbursement = self._reimbursement("pending")

        response = self._withdraw(reimbursement)

        self.assertEqual(200, response.status_code, response.content)
        reimbursement.refresh_from_db()
        self.assertEqual("withdrawn", reimbursement.status)

    def test_owner_cannot_withdraw_approved_request_to_refile_it(self):
        reimbursement = self._reimbursement("approved")

        response = self._withdraw(reimbursement)

        self.assertEqual(403, response.status_code)
        reimbursement.refresh_from_db()
        self.assertEqual("approved", reimbursement.status)
        # So the same killmail still can't be filed again.
        self.assertTrue(duplicate_kill(SimpleNamespace(killmail_id=KM_ID)))

    def test_a_processor_cannot_decide_their_own_request(self):
        reimbursement = self._reimbursement("pending")
        with patch(
            "srp.endpoints.requests.patch_request.can_use_feature"
        ) as f:
            f.return_value = True
            response = self.client.patch(
                f"{BASE_URL}/{reimbursement.id}",
                {"status": "approved"},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(403, response.status_code)
        reimbursement.refresh_from_db()
        self.assertEqual("pending", reimbursement.status)

    def test_a_processor_can_still_decide_someone_elses_request(self):
        other = User.objects.create(username="pilot2")
        reimbursement = self._reimbursement("pending")
        EveFleetShipReimbursement.objects.filter(pk=reimbursement.pk).update(
            user=other
        )
        with (
            patch(
                "srp.endpoints.requests.patch_request.can_use_feature",
                return_value=True,
            ),
            patch(
                "srp.endpoints.requests.helpers.can_use_feature",
                return_value=True,
            ),
            patch(
                "srp.endpoints.requests.patch_request.send_decision_notification"
            ),
        ):
            response = self.client.patch(
                f"{BASE_URL}/{reimbursement.id}",
                {"status": "approved"},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(200, response.status_code, response.content)
        reimbursement.refresh_from_db()
        self.assertEqual("approved", reimbursement.status)

    def test_owner_cannot_withdraw_rejected_request(self):
        reimbursement = self._reimbursement("rejected")

        response = self._withdraw(reimbursement)

        self.assertEqual(403, response.status_code)
        reimbursement.refresh_from_db()
        self.assertEqual("rejected", reimbursement.status)


class PodReimbursementProgramTest(TestCase):
    def test_pod_program_amount_history(self):
        pod = EveFittingPod.objects.create(
            name="Test Pod",
            pod_format="Implant A",
        )
        program = PodReimbursementProgram.objects.create(fitting_pod=pod)
        PodReimbursementProgramAmount.objects.create(
            program=program,
            srp_value=25_000_000,
        )
        latest = program.amounts.order_by("-created_at", "-id").first()
        self.assertEqual(latest.srp_value, 25_000_000)


class SrpEsiFailureTestCase(SrpWithdrawTestCase):
    """ESI 906 on SRP endpoints is a handled answer (MINMATAR-REST-API-P5)."""

    @patch("srp.helpers.EsiClient")
    def test_failed_decision_mail_still_saves_and_reports_esi_error(
        self, esi_mock
    ):
        self.make_superuser()
        esi_mock.return_value.send_evemail.return_value = EsiResponse(
            906, response="CSPA charge required"
        )
        reimbursement = self._reimbursement("pending")

        with self.assertLogs("srp.endpoints.requests.patch_request") as logs:
            response = self.client.patch(
                f"{BASE_URL}/{reimbursement.id}",
                {"status": "approved"},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )

        self.assertEqual(200, response.status_code, response.content)
        body = response.json()
        self.assertEqual("Success", body["database_update_status"])
        self.assertEqual(
            "Error sending mail: Error calling ESI (906): CSPA charge required",
            body["evemail_status"],
        )
        reimbursement.refresh_from_db()
        self.assertEqual("approved", reimbursement.status)
        self.assertNotIn("Cannot return data", "\n".join(logs.output))
        self.assertTrue(all(r.exc_info is None for r in logs.records))

    @patch("srp.helpers.EsiClient")
    def test_failed_killmail_fetch_says_esi_did_not_answer(self, esi_mock):
        self.make_superuser()
        esi_mock.return_value.get_character_killmail.return_value = (
            EsiResponse(906)
        )
        response = self.client.post(
            f"{BASE_URL}",
            {"external_killmail_link": KM_LINK, "comments": "Primaried first"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        # 906: the client couldn't reach ESI, so try again (#3450, FLT-8).
        self.assertEqual(503, response.status_code, response.content)
        self.assertEqual(KILLMAIL_UNAVAILABLE, response.json()["detail"])


SPAM_BLOCKED = EsiResponse(
    906,
    response=(
        "HTTP 520: MailStopSpamming, details: {'remainingTime': 66945888}"
    ),
)


class SrpBlockedMailTestCase(SrpWithdrawTestCase):
    """EVE's spam limit blocks decision mails sent in a row: they go out
    later instead of never."""

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)

    def _decide(self, reimbursement):
        self.make_superuser()
        return self.client.patch(
            f"{BASE_URL}/{reimbursement.id}",
            {"status": "approved"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    @patch("srp.tasks.send_blocked_decision_mail.apply_async")
    @patch("srp.helpers.EsiClient")
    def test_blocked_mail_is_queued(self, esi_mock, queue_mock):
        esi_mock.return_value.send_evemail.return_value = SPAM_BLOCKED
        reimbursement = self._reimbursement("pending")

        response = self._decide(reimbursement)

        self.assertEqual("Queued", response.json()["evemail_status"])
        options = queue_mock.call_args.kwargs
        self.assertEqual([reimbursement.id, "approved"], options["args"][:2])
        self.assertGreaterEqual(options["countdown"], 300)

    @patch("srp.tasks.send_blocked_decision_mail.apply_async")
    @patch("srp.helpers.EsiClient")
    def test_a_rate_limited_mail_is_queued(self, esi_mock, queue_mock):
        esi_mock.return_value.send_evemail.return_value = EsiResponse(429)
        response = self._decide(self._reimbursement("pending"))

        self.assertEqual("Queued", response.json()["evemail_status"])
        queue_mock.assert_called_once()

    @patch("srp.tasks.send_blocked_decision_mail.apply_async")
    @patch("srp.helpers.EsiClient")
    def test_other_failures_are_not_queued(self, esi_mock, queue_mock):
        esi_mock.return_value.send_evemail.return_value = EsiResponse(
            906, response="timed out"
        )
        response = self._decide(self._reimbursement("pending"))

        self.assertIn("timed out", response.json()["evemail_status"])
        queue_mock.assert_not_called()

    @patch(
        "srp.tasks.send_blocked_decision_mail.apply_async",
        side_effect=ConnectionError("no broker"),
    )
    @patch("srp.helpers.EsiClient")
    def test_a_mail_that_cannot_be_queued_is_reported(
        self, esi_mock, queue_mock
    ):
        esi_mock.return_value.send_evemail.return_value = SPAM_BLOCKED
        response = self._decide(self._reimbursement("pending"))

        self.assertEqual(200, response.status_code, response.content)
        self.assertIn("MailStopSpamming", response.json()["evemail_status"])
        queue_mock.assert_called_once()

    @patch("srp.helpers.EsiClient")
    def test_retry_sends_the_rejection_with_its_reason(self, esi_mock):
        send = esi_mock.return_value.send_evemail
        send.return_value = EsiResponse(201, data=1)
        reimbursement = self._reimbursement("rejected")
        reimbursement.denial_reason = "Not a doctrine fit"
        reimbursement.save()

        result = send_blocked_decision_mail(reimbursement.id, "rejected", 0)

        self.assertEqual("sent", result)
        self.assertIn(
            "Reason: Not a doctrine fit", send.call_args.args[0]["body"]
        )

    @patch("srp.tasks.send_blocked_decision_mail.apply_async")
    @patch("srp.helpers.EsiClient")
    def test_a_pilot_mailed_meanwhile_is_not_mailed_twice(
        self, esi_mock, queue_mock
    ):
        send = esi_mock.return_value.send_evemail
        send.side_effect = [SPAM_BLOCKED, EsiResponse(201, data=1)]
        reimbursement = self._reimbursement("pending")
        self._decide(reimbursement)
        # Reopened, and approved again once the block lifted.
        EveFleetShipReimbursement.objects.update(status="pending")
        again = self._decide(reimbursement)
        self.assertEqual("Success", again.json()["evemail_status"])

        result = send_blocked_decision_mail(
            *queue_mock.call_args.kwargs["args"]
        )

        self.assertEqual("already mailed", result)
        self.assertEqual(2, send.call_count)

    @patch("srp.helpers.EsiClient")
    def test_retry_skips_a_decision_that_changed(self, esi_mock):
        reimbursement = self._reimbursement("rejected")

        result = send_blocked_decision_mail(reimbursement.id, "approved", 0)

        self.assertEqual("decision changed", result)
        esi_mock.return_value.send_evemail.assert_not_called()

    @patch("srp.tasks.send_blocked_decision_mail.retry", side_effect=Retry)
    @patch("srp.helpers.EsiClient")
    def test_a_block_that_never_lifts_ends_in_an_error(
        self, esi_mock, retry_mock
    ):
        """Waits longer each time, then gives up with one error."""
        esi_mock.return_value.send_evemail.return_value = SPAM_BLOCKED
        reimbursement = self._reimbursement("approved")
        waits = []
        for retries in range(3):
            send_blocked_decision_mail.push_request(retries=retries)
            self.addCleanup(send_blocked_decision_mail.pop_request)
            with self.assertRaises(Retry):
                send_blocked_decision_mail.run(reimbursement.id, "approved", 0)
            waits.append(retry_mock.call_args.kwargs["countdown"] // 60)
        self.assertTrue(15 <= waits[0] <= 20, waits)
        self.assertTrue(30 <= waits[1] <= 35, waits)

        send_blocked_decision_mail.push_request(retries=3)
        self.addCleanup(send_blocked_decision_mail.pop_request)
        with self.assertLogs("srp.tasks", "ERROR") as logs:
            result = send_blocked_decision_mail.run(
                reimbursement.id, "approved", 0
            )
        self.assertEqual("failed", result)
        self.assertEqual(1, len(logs.records))

    @patch("srp.helpers.EsiClient")
    def test_retry_stops_on_an_error_that_may_have_sent(self, esi_mock):
        send = esi_mock.return_value.send_evemail
        send.return_value = EsiResponse(906, response="timed out")
        reimbursement = self._reimbursement("approved")

        with self.assertLogs("srp.tasks", "ERROR"):
            result = send_blocked_decision_mail(
                reimbursement.id, "approved", 0
            )

        self.assertEqual("failed", result)
        send.assert_called_once()


class SrpRejectionReasonTestCase(SrpWithdrawTestCase):
    """Owner decision 2026-12-07 (#3470, FLT-9 follow-up): a rejection
    needs a reason, and the pilot's mail says it."""

    def _patch(self, url, reimbursement, payload):
        return self.client.patch(
            f"{url}/{reimbursement.id}",
            payload,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    @patch("srp.helpers.EsiClient")
    def test_rejection_without_a_reason_is_refused(self, esi_mock):
        self.make_superuser()
        reimbursement = self._reimbursement("pending")

        response = self._patch(
            BASE_URL, reimbursement, {"status": "rejected", "reason": "  "}
        )

        self.assertEqual(400, response.status_code, response.content)
        reimbursement.refresh_from_db()
        self.assertEqual("pending", reimbursement.status)
        esi_mock.return_value.send_evemail.assert_not_called()

    @patch("srp.helpers.EsiClient")
    def test_v2_rejection_without_a_reason_is_refused(self, esi_mock):
        self.make_superuser()
        reimbursement = self._reimbursement("pending")

        response = self._patch(
            BASE_URL_V2_REQUESTS, reimbursement, {"status": "rejected"}
        )

        self.assertEqual(400, response.status_code, response.content)
        esi_mock.return_value.send_evemail.assert_not_called()

    @patch("srp.helpers.EsiClient")
    def test_rejection_mail_includes_the_reason(self, esi_mock):
        self.make_superuser()
        esi_mock.return_value.send_evemail.return_value = EsiResponse(
            201, data=1
        )
        reimbursement = self._reimbursement("pending")

        response = self._patch(
            BASE_URL,
            reimbursement,
            {"status": "rejected", "reason": "Not a doctrine fit"},
        )

        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual("Success", response.json()["evemail_status"])
        reimbursement.refresh_from_db()
        self.assertEqual("rejected", reimbursement.status)
        mail = esi_mock.return_value.send_evemail.call_args.args[0]
        self.assertIn("Reason: Not a doctrine fit", mail["body"])

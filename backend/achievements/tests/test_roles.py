"""Fleets flown in each role, and the paper they earn."""

import re
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from achievements.constants import ROLE_SHIPS, paper_for
from achievements.helpers.refresh import refresh_roles
from achievements.models import PilotRoleCount
from achievements.tests.helpers import (
    CAPSULE,
    HAULER,
    MUNINN,
    SCIMITAR,
    make_fleet,
    make_pilot,
    seed_ships,
)
from fleets.models import (
    EveFleetInstanceMember,
    EveFleetInstanceMemberShipSnapshot,
)

GUIDES = {
    "logi": "remote-repair",
    "support": "fleet-support",
    "disruption": "fleet-disruption",
    "capacitor": "capacitor-warfare",
    "ewar": "electronic-warfare",
}


class RoleShipTests(SimpleTestCase):
    def test_ships_match_the_fleet_roles_guides(self):
        folder = (
            Path(settings.BASE_DIR).parent
            / "frontend/app/src/data/fleet-roles"
        )
        for role, guide in GUIDES.items():
            text = (folder / f"{guide}.ts").read_text(encoding="utf-8")
            only = re.search(r"ships_only: \[([^\]]*)\]", text)
            ids = (
                re.findall(r"\d+", only.group(1))
                if only
                else re.findall(r"rung: \d+, ship_type_id: (\d+)", text)
            )
            self.assertEqual({int(i) for i in ids}, ROLE_SHIPS[role], guide)

    def test_paper_gets_better_at_each_milestone(self):
        papers = {
            1: "first",
            2: "standard",
            24: "standard",
            25: "bronze",
            100: "silver",
            250: "gold",
            499: "gold",
            500: "platinum",
        }
        for fleets, paper in papers.items():
            self.assertEqual(paper_for("damage", fleets), paper, fleets)
        self.assertEqual(paper_for("ewar", 5), "bronze")
        self.assertEqual(paper_for("fleet-command", 100), "platinum")


class RoleCountTests(TestCase):
    def setUp(self):
        seed_ships()
        self.at = timezone.now() - timedelta(days=3)
        self.fc, (self.fc_main,) = make_pilot("Fc")
        self.user, (self.main, self.alt) = make_pilot("Bran", "Bran Alt")

    def counts(self, user=None):
        refresh_roles()
        return dict(
            PilotRoleCount.objects.filter(user=user or self.user).values_list(
                "role", "fleets"
            )
        )

    def test_a_fleet_counts_once_for_each_role(self):
        make_fleet(self.at, self.fc, (self.main, MUNINN), (self.alt, MUNINN))
        make_fleet(self.at, self.fc, (self.main, MUNINN), (self.alt, SCIMITAR))
        self.assertEqual(self.counts(), {"damage": 2, "logi": 1})

    def test_haulers_have_no_role(self):
        make_fleet(self.at, self.fc, (self.main, HAULER))
        self.assertEqual(self.counts(), {})

    def test_a_pilot_who_ended_in_a_capsule_keeps_their_role(self):
        make_fleet(self.at, self.fc, (self.main, CAPSULE))
        EveFleetInstanceMemberShipSnapshot.objects.create(
            member=EveFleetInstanceMember.objects.get(),
            ship_type_id=SCIMITAR,
            ship_name="",
            solar_system_id=1,
            solar_system_name="",
        )
        self.assertEqual(self.counts(), {"logi": 1})

    def test_fleets_led_leave_out_cancelled_and_coming_ones(self):
        make_fleet(self.at, self.fc)
        make_fleet(self.at, self.fc, status="cancelled")
        make_fleet(timezone.now() + timedelta(days=1), self.fc)
        self.assertEqual(self.counts(self.fc), {"fleet-command": 1})

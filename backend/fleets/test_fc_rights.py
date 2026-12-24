"""Who has the FC's rights on a fleet: its creator, while in the community
(fleets/helpers/fc_rights.py)."""

from datetime import timedelta

import factory
from django.contrib.auth.models import Group
from django.db.models import signals
from django.test import Client
from django.utils import timezone

from app.testing import make_token
from campaigns.tests.helpers import make_campaign
from combatlog.models import CombatLog
from fleets.helpers.fc_rights import is_fleet_fc
from fleets.models import EveFleetAar
from fleets.test_group_fleets import (
    GroupFleetTestBase,
    setUpModule,
    tearDownModule,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import (
    AffiliationType,
    UserAffiliation,
    UserCommunityStatus,
)
from tribes.tests.publishing_fixtures import make_user

__all__ = ["setUpModule", "tearDownModule"]

AAR = {
    "title": "Hold the line",
    "prologue": "We formed.",
    "moments": [],
    "went_well": [],
    "next_time": [],
    "closing": "",
    "battle_report": False,
    "image_ids": [],
    "editor": "",
    "loaded": "",
    "post": True,
}


class FcRightsTests(GroupFleetTestBase):
    def setUp(self):
        super().setUp()
        with factory.django.mute_signals(signals.post_save):
            for priority, name in enumerate(
                ("Associate", "Militia", "Alliance")
            ):
                alliance = AffiliationType.objects.create(
                    name=name,
                    group=Group.objects.create(name=name),
                    priority=priority,
                )
        SyncCommand().handle()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.fc = make_user("line_fc")
        self.other = make_user("other_pilot")
        with factory.django.mute_signals(signals.post_save):
            for user in (self.fc, self.other):
                UserAffiliation.objects.create(user=user, affiliation=alliance)
        self.upcoming = self.alliance_fleet(created_by=self.fc)
        self.flown = self.alliance_fleet(
            created_by=self.fc,
            status="complete",
            start_time=timezone.now() - timedelta(hours=3),
        )

    def leave(self):
        with factory.django.mute_signals(
            signals.pre_delete, signals.post_delete
        ):
            UserAffiliation.objects.filter(user=self.fc).delete()

    def code(self, method, fleet, suffix="", data=None):
        path = f"/{fleet.pk}{suffix}"
        return self.call(method, path, self.fc, data).status_code

    def test_fc_in_the_alliance_runs_their_fleet(self):
        self.assertEqual(self.code("get", self.upcoming), 200)
        self.assertEqual(self.code("get", self.upcoming, "/scouting"), 200)
        self.assertEqual(self.code("get", self.flown, "/aar/draft"), 200)

    def test_page_needs_the_community(self):
        self.leave()
        self.assertEqual(self.code("get", self.upcoming), 403)

    def test_scouting_needs_the_community(self):
        self.leave()
        self.assertEqual(self.code("get", self.upcoming, "/scouting"), 403)

    def test_report_needs_the_community(self):
        self.leave()
        self.assertEqual(self.code("put", self.flown, "/aar", AAR), 403)
        self.assertFalse(EveFleetAar.objects.exists())

    def test_pre_ping_needs_the_community(self):
        self.leave()
        self.assertEqual(self.code("post", self.upcoming, "/preping"), 403)

    def test_tracking_needs_the_community(self):
        self.leave()
        self.assertEqual(
            self.code("post", self.upcoming, "/tracking", {}), 403
        )

    def test_private_fleet_needs_the_community(self):
        fleet = self.alliance_fleet(created_by=self.fc, invite_only=True)
        self.assertEqual(self.code("get", fleet), 200)
        self.leave()
        self.assertEqual(self.code("get", fleet), 404)

    def test_combat_logs_need_the_community(self):
        log = CombatLog.objects.create(
            log_text="", created_by=self.other, fleet=self.flown
        )

        def read():
            return Client().get(
                f"/api/combatlog/{log.pk}",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.fc)}",
            )

        self.assertEqual(read().status_code, 200)
        self.leave()
        self.assertEqual(read().status_code, 403)

    def test_fc_on_leave_keeps_their_fleet(self):
        with factory.django.mute_signals(signals.post_save):
            UserCommunityStatus.objects.create(user=self.fc, status="on_leave")
        self.assertEqual(self.code("get", self.upcoming), 200)

    def test_allied_fc_needs_no_affiliation(self):
        self.leave()
        fleet = self.alliance_fleet(
            created_by=self.fc, ally_fleet=True, campaign=make_campaign()
        )
        self.assertTrue(is_fleet_fc(self.fc, fleet))

    def test_other_pilots_never_have_them(self):
        self.assertFalse(is_fleet_fc(self.other, self.upcoming))
        self.assertFalse(is_fleet_fc(None, self.upcoming))

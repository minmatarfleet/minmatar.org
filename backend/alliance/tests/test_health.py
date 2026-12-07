"""Tests for alliance health compute and snapshot payload helpers."""

from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.db.models import signals
from django.utils import timezone
from app.test import TestCase
from groups.models import UserCommunityStatus, UserCommunityStatusHistory

from alliance.helpers.health import (
    classify_quiet_attention,
    compute_alliance_health,
    save_snapshot,
)
from alliance.helpers.hygiene import onboarding_rows
from alliance.models import AllianceHealthSnapshot
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EveCorporation,
    EvePlayer,
)
from fleets.models import (
    EveFleet,
    EveFleetAudience,
    EveFleetInstance,
    EveFleetInstanceMember,
)


class AllianceHealthComputeTestCase(TestCase):
    def setUp(self):
        signals.post_save.disconnect(
            sender=Group,
            dispatch_uid="group_post_save",
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through,
            dispatch_uid="user_group_changed",
        )
        signals.post_save.disconnect(
            sender=EveFleet,
            dispatch_uid="update_fleet_schedule_on_save",
        )
        Group.objects.get_or_create(name="Trial")
        Group.objects.get_or_create(name="On Leave")
        self.now = timezone.now()
        self.alliance = EveAlliance.objects.create(
            alliance_id=99011978,
            name="Minmatar Fleet Alliance",
            ticker="MFA",
        )
        self.corp = EveCorporation.objects.create(
            corporation_id=1000001,
            name="Test Corp",
            ticker="TEST",
            alliance=self.alliance,
            member_count=2,
        )
        self.user = User.objects.create_user(username="pilot_one")
        self.user2 = User.objects.create_user(username="pilot_two")
        self.char = EveCharacter.objects.create(
            character_id=900001,
            character_name="Pilot One",
            corporation_id=1000001,
            user=self.user,
        )
        self.char2 = EveCharacter.objects.create(
            character_id=900002,
            character_name="Pilot Two",
            corporation_id=1000001,
            user=self.user2,
        )
        EvePlayer.objects.create(
            nickname="pilot_one",
            user=self.user,
            primary_character=self.char,
        )
        EvePlayer.objects.create(
            nickname="pilot_two",
            user=self.user2,
            primary_character=self.char2,
        )
        EveCharacter.objects.create(
            character_id=900003,
            character_name="Ghost Pilot",
            corporation_id=1000001,
            user=None,
        )
        UserCommunityStatus.objects.create(
            user=self.user, status=UserCommunityStatus.STATUS_ACTIVE
        )
        UserCommunityStatus.objects.create(
            user=self.user2, status=UserCommunityStatus.STATUS_TRIAL
        )

        audience = EveFleetAudience.objects.create(name="Alliance Health Test")
        fleet = EveFleet.objects.create(
            description="test",
            type="strategic",
            start_time=self.now - timedelta(days=2),
            audience=audience,
        )
        instance = EveFleetInstance.objects.create(
            id=91001,
            eve_fleet=fleet,
        )
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=900001,
            character_name="Pilot One",
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=1,
            ship_name="Ship",
            solar_system_id=1,
            solar_system_name="System",
            squad_id=1,
            wing_id=1,
        )
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            join_time=self.now - timedelta(days=2)
        )

    def test_alumni_leave_the_roster_and_its_counts(self):
        UserCommunityStatus.objects.filter(user=self.user2).update(
            status=UserCommunityStatus.STATUS_ALUMNI
        )
        payload = compute_alliance_health(now=self.now)
        self.assertEqual(payload["roster_people"], 1)
        self.assertEqual(payload["status"]["trial"], 0)
        self.assertNotIn("alumni", payload["status"])
        hygiene_ids = {
            row.get("user_id")
            for section in payload["hygiene"].values()
            for rows in (section.get("buckets") or section).values()
            if isinstance(rows, list)
            for row in rows
        }
        self.assertNotIn(self.user2.id, hygiene_ids)

    def test_map_counts_fleet_attendee(self):
        payload = compute_alliance_health(now=self.now)
        self.assertEqual(payload["map_30d"], 1)
        self.assertEqual(payload["map_7d"], 1)
        self.assertEqual(payload["signals_30d"]["fleets"], 1)
        self.assertEqual(payload["roster_people"], 2)
        self.assertEqual(payload["status"]["active"], 1)
        self.assertEqual(payload["status"]["trial"], 1)
        hygiene = payload["hygiene"]
        self.assertIn("trial", hygiene)
        self.assertIn("leave", hygiene)
        self.assertIn("approve", hygiene["trial"]["counts"])
        self.assertIn("recommended", hygiene["leave"]["counts"])
        # Trial user with no activity and short tenure → nudge (new trial)
        # or fail if tenure ≥60d; test corp has no history so fallback.
        self.assertGreaterEqual(hygiene["trial"]["counts"]["nudge"], 0)
        self.assertIn("status_windows", payload)
        self.assertIn("d30", payload["status_windows"]["active"])
        self.assertIn("unknown_characters", payload)
        names = {
            row["character_name"] for row in payload["unknown_characters"]
        }
        self.assertIn("Ghost Pilot", names)
        if payload["monthly"]:
            self.assertIn("small_gang", payload["monthly"][0])
            self.assertNotIn("supply", payload["monthly"][0])

    def _add_fleet_member(
        self, character_id, character_name, instance_id, days_ago
    ):
        audience = EveFleetAudience.objects.get(name="Alliance Health Test")
        fleet = EveFleet.objects.create(
            description="test",
            type="strategic",
            start_time=self.now - timedelta(days=days_ago),
            audience=audience,
        )
        instance = EveFleetInstance.objects.create(
            id=instance_id,
            eve_fleet=fleet,
        )
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character_id,
            character_name=character_name,
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=1,
            ship_name="Ship",
            solar_system_id=1,
            solar_system_name="System",
            squad_id=1,
            wing_id=1,
        )
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            join_time=self.now - timedelta(days=days_ago)
        )

    def test_quiet_dark_requires_prior_activity(self):
        gone = User.objects.create_user(username="pilot_gone")
        gone_char = EveCharacter.objects.create(
            character_id=900004,
            character_name="Pilot Gone",
            corporation_id=1000001,
            user=gone,
        )
        EvePlayer.objects.create(
            nickname="pilot_gone",
            user=gone,
            primary_character=gone_char,
        )
        UserCommunityStatus.objects.create(
            user=gone, status=UserCommunityStatus.STATUS_ACTIVE
        )
        self._add_fleet_member(900004, "Pilot Gone", 91002, days_ago=120)

        payload = compute_alliance_health(now=self.now)
        dark = payload["attention"]["dark"]
        dark_ids = {p["user_id"] for p in dark}
        self.assertIn(gone.id, dark_ids)
        self.assertNotIn(self.user2.id, dark_ids)
        self.assertNotIn(self.user.id, dark_ids)
        quiet = next(p for p in dark if p["user_id"] == gone.id)
        self.assertEqual(quiet["character_id"], 900004)
        self.assertEqual(quiet["corporation_id"], 1000001)
        self.assertGreaterEqual(quiet["active_months"], 1)

    def _trial_day(self, payload):
        for rows in payload["hygiene"]["trial"]["buckets"].values():
            for row in rows:
                if row.get("user_id") == self.user2.id:
                    return row["alliance_days"]
        return None

    def test_days_on_leave_dont_count_toward_trial(self):
        """50 days since the trial began, 10 of them on leave: day 40."""
        UserCommunityStatusHistory.objects.filter(user=self.user2).delete()
        for from_status, to_status, days_ago in (
            (None, "trial", 50),
            ("trial", "on_leave", 30),
            ("on_leave", "trial", 20),
        ):
            row = UserCommunityStatusHistory.objects.create(
                user=self.user2, from_status=from_status, to_status=to_status
            )
            UserCommunityStatusHistory.objects.filter(pk=row.pk).update(
                changed_at=self.now - timedelta(days=days_ago)
            )
        payload = compute_alliance_health(now=self.now)
        self.assertEqual(self._trial_day(payload), 40)

    def test_alts_on_one_mail_count_one_kill(self):
        """Two alts of a trial pilot and a corp mate share one small-gang
        kill: the trial pilot has one kill, not two."""
        EveCharacter.objects.create(
            character_id=900005,
            character_name="Pilot Two Alt",
            corporation_id=1000001,
            user=self.user2,
        )
        mail = EveCharacterKillmail.objects.create(
            id=7001,
            killmail_id=7001,
            killmail_hash="hash",
            killmail_time=self.now - timedelta(days=3),
            solar_system_id=30002537,
            ship_type_id=587,
            victim_character_id=12345,
            attackers="[]",
            items="[]",
            character=self.char2,
        )
        for character_id in (900002, 900005, 900001):
            EveCharacterKillmailAttacker.objects.create(
                killmail=mail, character_id=character_id
            )

        payload = compute_alliance_health(now=self.now)

        trial = next(
            row
            for row in payload["hygiene"]["trial"]["buckets"]["current"]
            if row["user_id"] == self.user2.id
        )
        self.assertEqual(trial["kills"], 1)
        self.assertEqual(trial["kills_small"], 1)
        self.assertEqual(trial["slice_30d"], "1K")

    def test_save_snapshot(self):
        snap = save_snapshot(compute_alliance_health(now=self.now))
        self.assertEqual(AllianceHealthSnapshot.objects.count(), 1)
        self.assertEqual(snap.payload["goal_map"], 500)


class OnboardingRowsTestCase(TestCase):
    def test_onboarding_splits_trial_pilots(self):
        def row(user_id, pilot, alliance_days, fleets):
            return {
                "user_id": user_id,
                "pilot": pilot,
                "alliance_days": alliance_days,
                "fleets": fleets,
            }

        payload = {
            "hygiene": {
                "trial": {
                    "buckets": {
                        "current": [
                            row(1, "New", 2, 0),
                            row(2, "Warm", 20, 1),
                            row(3, "Set", 70, 5),
                        ]
                    }
                }
            }
        }
        first = onboarding_rows(payload, "first_week")
        self.assertEqual([r["pilot"] for r in first], ["New"])
        more = onboarding_rows(payload, "more_fleets")
        self.assertEqual([r["pilot"] for r in more], ["Warm"])

    def test_legacy_snapshot_without_current_bucket(self):
        payload = {
            "hygiene": {
                "trial": {
                    "buckets": {
                        "approve": [
                            {"user_id": 1, "alliance_days": 3, "fleets": 0}
                        ],
                        "nudge": [
                            {"user_id": 2, "alliance_days": 30, "fleets": 2}
                        ],
                    }
                }
            }
        }
        self.assertEqual(
            [r["user_id"] for r in onboarding_rows(payload, "first_week")],
            [1],
        )
        self.assertEqual(
            [r["user_id"] for r in onboarding_rows(payload, "more_fleets")],
            [2],
        )
        self.assertEqual(onboarding_rows({}, "first_week"), [])


class AllianceHealthApiRemovedTestCase(TestCase):
    def test_health_endpoints_are_gone(self):
        for path in ("overview", "trials", "status", "timezone-roles"):
            response = self.client.get(f"/api/alliance/health/{path}")
            self.assertEqual(response.status_code, 404, path)


class ClassifyQuietAttentionTestCase(TestCase):
    def test_never_active_is_not_dark(self):
        now = timezone.now()
        fading, dark, seasonal = classify_quiet_attention(
            eligible={1, 2},
            active_30d=set(),
            active_90d=set(),
            last_activity={},
            months_active={},
            now=now,
        )
        self.assertEqual(fading, set())
        self.assertEqual(dark, set())
        self.assertEqual(seasonal, set())

    def test_zero_active_months_is_not_dark(self):
        now = timezone.now()
        fading, dark, seasonal = classify_quiet_attention(
            eligible={1},
            active_30d=set(),
            active_90d=set(),
            last_activity={1: now - timedelta(days=120)},
            months_active={},
            now=now,
        )
        self.assertEqual(dark, set())
        self.assertEqual(fading, set())
        self.assertEqual(seasonal, set())

    def test_prior_activity_is_dark(self):
        now = timezone.now()
        last = now - timedelta(days=120)
        fading, dark, seasonal = classify_quiet_attention(
            eligible={1},
            active_30d=set(),
            active_90d=set(),
            last_activity={1: last},
            months_active={1: {"2026-04"}},
            now=now,
        )
        self.assertEqual(dark, {1})
        self.assertEqual(fading, set())
        self.assertEqual(seasonal, set())

    def test_recent_90d_activity_is_fading(self):
        now = timezone.now()
        fading, dark, seasonal = classify_quiet_attention(
            eligible={1},
            active_30d=set(),
            active_90d={1},
            last_activity={1: now - timedelta(days=45)},
            months_active={1: {"2026-07"}},
            now=now,
        )
        self.assertEqual(fading, {1})
        self.assertEqual(dark, set())
        self.assertEqual(seasonal, set())

    def test_three_active_months_is_seasonal(self):
        now = timezone.now()
        fading, dark, seasonal = classify_quiet_attention(
            eligible={1},
            active_30d=set(),
            active_90d=set(),
            last_activity={1: now - timedelta(days=120)},
            months_active={1: {"2026-01", "2026-03", "2026-06"}},
            now=now,
        )
        self.assertEqual(seasonal, {1})
        self.assertEqual(dark, {1})
        self.assertEqual(fading, set())

"""get_user_feature_codes must agree with can_use_feature for every code."""

from unittest.mock import patch

from django.contrib.auth.models import Group, Permission, User
from django.db import connection
from django.db.models import signals
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from fleets.models import EveFleet
from groups.features.registry import FEATURE_DEFINITIONS
from groups.helpers.feature_access import (
    _load_feature_cache,
    can_use_feature,
    clear_feature_cache,
    get_user_feature_codes,
)
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import (
    AffiliationType,
    PilotFeature,
    UserAffiliation,
    UserCommunityStatus,
)
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from tribes.models import TribeGroupChief


def _perm(dotted: str) -> Permission:
    app_label, codename = dotted.split(".")
    return Permission.objects.get(
        content_type__app_label=app_label, codename=codename
    )


class FeatureCodesTestCase(TestCase):
    """Archetype users against real registry wiring."""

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
        self.affiliations = {
            name: AffiliationType.objects.create(
                name=name,
                group=Group.objects.create(name=f"{name} Group"),
                priority=priority,
                default=False,
            )
            for name, priority in (
                ("Alliance", 40),
                ("Associate", 30),
                ("Militia", 20),
                ("Guest", 10),
            )
        }
        self.tech_team = Group.objects.create(name="Technology Team")
        pulse = Tribe.objects.create(name="Pulse", slug="pulse")
        self.thinkspeak = TribeGroup.objects.create(
            tribe=pulse, name="Thinkspeak", code="pulse.thinkspeak"
        )
        supply = Tribe.objects.create(name="Supply", slug="supply")
        self.mining = TribeGroup.objects.create(
            tribe=supply, name="Mining", code="supply.mining"
        )
        self.market = TribeGroup.objects.create(
            tribe=supply, name="Market", code="supply.market"
        )
        clear_feature_cache()
        SyncCommand().handle()
        clear_feature_cache()

    def tearDown(self):
        clear_feature_cache()

    def _user(self, name, affiliation=None, status=None, **kwargs):
        user = User.objects.create_user(username=name, **kwargs)
        if affiliation:
            UserAffiliation.objects.create(
                user=user, affiliation=self.affiliations[affiliation]
            )
        if status:
            UserCommunityStatus.objects.create(user=user, status=status)
        return user

    def _archetypes(self):
        users = [
            self._user("guestless"),
            self._user("inactive", "Alliance", is_active=False),
            self._user(
                "inactive_superuser", is_active=False, is_superuser=True
            ),
            self._user("superuser", is_superuser=True),
        ]
        for name in self.affiliations:
            users.append(self._user(f"aff_{name}", name))
        users.append(self._user("on_leave", "Alliance", status="on_leave"))
        users.append(self._user("trial", "Alliance", status="trial"))

        legacy = self._user("legacy_holder", "Associate", status="on_leave")
        for dotted in {
            d.legacy_permission
            for d in FEATURE_DEFINITIONS.values()
            if d.legacy_permission
        }:
            legacy.user_permissions.add(_perm(dotted))
        users.append(legacy)

        staff = self._user("staff_holder")
        for dotted in {
            d.staff_permission
            for d in FEATURE_DEFINITIONS.values()
            if d.staff_permission
        }:
            staff.user_permissions.add(_perm(dotted))
        users.append(staff)

        group_perm = self._user("group_perm_holder", "Militia")
        group_perm.groups.add(self.affiliations["Militia"].group)
        self.affiliations["Militia"].group.permissions.add(
            _perm("fleets.manage_any_fleet"),
            _perm("eveonline.add_evecharactertag"),
        )
        users.append(group_perm)

        tech = self._user("tech", "Guest", status="on_leave")
        tech.groups.add(self.tech_team)
        users.append(tech)

        thinker = self._user("thinker", "Associate")
        TribeGroupMembership.objects.create(
            user=thinker,
            tribe_group=self.thinkspeak,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        TribeGroupMembership.objects.create(
            user=thinker,
            tribe_group=self.market,
            status="pending",
        )
        users.append(thinker)

        group_chief = self._user("group_chief", "Alliance")
        TribeGroupChief.objects.create(
            tribe_group=self.mining, region="US", user=group_chief
        )
        users.append(group_chief)

        tribe_chief = self._user("tribe_chief", "Alliance")
        self.mining.tribe.chief = tribe_chief
        self.mining.tribe.save()
        users.append(tribe_chief)
        return users

    def test_matches_can_use_feature_for_every_code(self):
        for user in self._archetypes():
            expected = [
                code
                for code in sorted(FEATURE_DEFINITIONS)
                if can_use_feature(user, code)
            ]
            with self.subTest(user=user.username):
                self.assertEqual(get_user_feature_codes(user), expected)

    def test_matches_with_missing_and_inactive_rows(self):
        users = self._archetypes()
        PilotFeature.objects.filter(code="fleets.view").delete()
        PilotFeature.objects.filter(code="tribes.roster.view").update(
            is_active=False
        )
        clear_feature_cache()
        for user in users:
            expected = [
                code
                for code in sorted(FEATURE_DEFINITIONS)
                if can_use_feature(user, code)
            ]
            with self.subTest(user=user.username):
                self.assertEqual(get_user_feature_codes(user), expected)

    def test_superuser_gets_every_code(self):
        user = self._user("root", is_superuser=True)
        self.assertEqual(
            get_user_feature_codes(user), sorted(FEATURE_DEFINITIONS)
        )

    def test_inactive_and_anonymous_get_nothing(self):
        self.assertEqual(get_user_feature_codes(None), [])
        user = self._user("gone", "Alliance", is_active=False)
        self.assertEqual(get_user_feature_codes(user), [])

    def test_new_site_gates_keep_todays_audience(self):
        """Unwired, legacy-backed codes grant exactly the old permission."""
        alliance = self._user("plain_alliance", "Alliance")
        holder = self._user("tag_holder", "Guest")
        holder.user_permissions.add(_perm("eveonline.add_evecharactertag"))

        for code in (
            "tribes.roster.view",
            "industry.industrialists.view",
            "characters.readiness",
        ):
            with self.subTest(code=code):
                self.assertNotIn(code, get_user_feature_codes(alliance))
                self.assertIn(code, get_user_feature_codes(holder))

        for code in (
            "campaigns.coordination",
            "esi_health.manage",
            "site.debug_pages",
            "characters.lookup",
            "site.all_pages",
            "voice.admin",
        ):
            with self.subTest(code=code):
                staff = self._user(f"staff_{code}", "Alliance")
                staff.groups.add(self.tech_team)
                self.assertNotIn(code, get_user_feature_codes(staff))

    def test_content_manage_follows_thinkspeak_membership(self):
        member = self._user("ts_member", "Guest", status="on_leave")
        TribeGroupMembership.objects.create(
            user=member,
            tribe_group=self.thinkspeak,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        applicant = self._user("ts_applicant", "Alliance")
        TribeGroupMembership.objects.create(
            user=applicant,
            tribe_group=self.thinkspeak,
            status="pending",
        )
        self.assertIn("content.manage", get_user_feature_codes(member))
        self.assertNotIn("content.manage", get_user_feature_codes(applicant))

    def test_lookups_are_loaded_once(self):
        user = self._user("busy", "Alliance", status="trial")
        user.groups.add(self.tech_team)
        TribeGroupMembership.objects.create(
            user=user,
            tribe_group=self.thinkspeak,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        get_user_feature_codes(user)  # warm the feature row cache
        user = User.objects.get(pk=user.pk)
        # affiliation, community status, auth groups, active memberships,
        # chiefships, added characters, user permissions, group permissions.
        with self.assertNumQueries(8):
            get_user_feature_codes(user)

    def test_lookups_are_not_memoized_outside_a_batch(self):
        user = self._user("changing", "Guest")
        self.assertFalse(can_use_feature(user, "fleets.create"))
        UserAffiliation.objects.filter(user=user).update(
            affiliation=self.affiliations["Alliance"]
        )
        self.assertTrue(can_use_feature(user, "fleets.create"))

    def _wire_extra_features(self, count: int) -> list[PilotFeature]:
        """Active features, each wired to an affiliation, a tribe group and
        an auth group, as the production registry is."""
        features = []
        first = PilotFeature.objects.filter(code__startswith="test.").count()
        for index in range(first, first + count):
            feature = PilotFeature.objects.create(
                code=f"test.extra_{index}",
                label=f"Extra {index}",
                scope="affiliation",
            )
            feature.affiliations.add(self.affiliations["Alliance"])
            feature.tribe_groups.add(self.mining)
            feature.auth_groups.add(self.tech_team)
            features.append(feature)
        return features

    def test_cold_feature_cache_loads_in_four_queries(self):
        """The rebuild reads the prefetch: the features, then one query for
        each of affiliations, tribe groups and auth groups (#3529: it ran
        three more for every feature, 253 in production)."""
        self._wire_extra_features(3)
        clear_feature_cache()
        with self.assertNumQueries(4):
            _load_feature_cache()

    def test_cold_cache_queries_do_not_grow_with_features(self):
        self._wire_extra_features(1)
        clear_feature_cache()
        with CaptureQueriesContext(connection) as few:
            _load_feature_cache()
        self._wire_extra_features(8)[-1].tribe_groups.add(self.market)
        clear_feature_cache()
        with CaptureQueriesContext(connection) as many:
            snapshots = _load_feature_cache()
        self.assertIn("test.extra_8", snapshots)
        self.assertEqual(len(many), len(few))

    def test_snapshot_ids_match_relations(self):
        wired = self._wire_extra_features(2)[0]
        wired.tribe_groups.add(self.market)
        PilotFeature.objects.create(
            code="test.unwired", label="Unwired", scope="staff"
        )
        clear_feature_cache()
        snapshots = _load_feature_cache()
        features = PilotFeature.objects.filter(is_active=True)
        self.assertEqual(set(snapshots), {f.code for f in features})
        for feature in features:
            snapshot = snapshots[feature.code]
            with self.subTest(code=feature.code):
                self.assertEqual(
                    snapshot.affiliation_ids,
                    frozenset(
                        feature.affiliations.values_list("pk", flat=True)
                    ),
                )
                self.assertEqual(
                    snapshot.tribe_group_ids,
                    frozenset(
                        feature.tribe_groups.values_list("pk", flat=True)
                    ),
                )
                self.assertEqual(
                    snapshot.auth_group_ids,
                    frozenset(
                        feature.auth_groups.values_list("pk", flat=True)
                    ),
                )
        self.assertEqual(
            snapshots[wired.code].tribe_group_ids,
            frozenset({self.mining.pk, self.market.pk}),
        )
        unwired = snapshots["test.unwired"]
        self.assertEqual(unwired.affiliation_ids, frozenset())
        self.assertEqual(unwired.tribe_group_ids, frozenset())
        self.assertEqual(unwired.auth_group_ids, frozenset())

    def test_inactive_feature_is_left_out_of_the_snapshot(self):
        feature = self._wire_extra_features(1)[0]
        feature.is_active = False
        feature.save()
        clear_feature_cache()
        self.assertNotIn(feature.code, _load_feature_cache())

    def test_snapshot_is_kept_for_thirty_seconds_then_reloaded(self):
        """The per-process TTL: a rewired feature is not seen inside the
        window, and is after it."""
        feature = self._wire_extra_features(1)[0]
        clear_feature_cache()
        with patch(
            "groups.helpers.feature_access.time.monotonic", return_value=1000.0
        ):
            self.assertIn(
                self.mining.pk,
                _load_feature_cache()[feature.code].tribe_group_ids,
            )
            # Another worker's write: no signal reaches this process.
            feature.tribe_groups.through.objects.create(
                pilotfeature_id=feature.pk, tribegroup_id=self.market.pk
            )
            with patch(
                "groups.helpers.feature_access.time.monotonic",
                return_value=1029.0,
            ):
                with self.assertNumQueries(0):
                    stale = _load_feature_cache()[feature.code]
                self.assertNotIn(self.market.pk, stale.tribe_group_ids)
            with patch(
                "groups.helpers.feature_access.time.monotonic",
                return_value=1031.0,
            ):
                with self.assertNumQueries(4):
                    fresh = _load_feature_cache()[feature.code]
                self.assertIn(self.market.pk, fresh.tribe_group_ids)

    def test_rewiring_a_feature_in_this_process_shows_at_once(self):
        """The m2m signal clears the snapshot; no wait for the TTL."""
        feature = self._wire_extra_features(1)[0]
        clear_feature_cache()
        _load_feature_cache()
        feature.auth_groups.clear()
        self.assertEqual(
            _load_feature_cache()[feature.code].auth_group_ids, frozenset()
        )

    def test_features_sharing_a_tribe_group_each_keep_it(self):
        features = self._wire_extra_features(2)
        first, second = features[0], features[1]
        second.tribe_groups.add(self.market)
        clear_feature_cache()
        snapshots = _load_feature_cache()
        self.assertEqual(
            snapshots[first.code].tribe_group_ids, frozenset({self.mining.pk})
        )
        self.assertEqual(
            snapshots[second.code].tribe_group_ids,
            frozenset({self.mining.pk, self.market.pk}),
        )

    def test_matches_can_use_feature_after_a_cold_rebuild_with_new_rows(self):
        users = self._archetypes()
        self._wire_extra_features(4)
        PilotFeature.objects.create(
            code="test.unwired", label="Unwired", scope="affiliation"
        )
        for user in users:
            clear_feature_cache()
            expected = [
                code
                for code in sorted(FEATURE_DEFINITIONS)
                if can_use_feature(user, code)
            ]
            clear_feature_cache()
            with self.subTest(user=user.username):
                self.assertEqual(get_user_feature_codes(user), expected)

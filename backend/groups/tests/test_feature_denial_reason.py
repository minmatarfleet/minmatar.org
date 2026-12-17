"""A refused feature says why, so the site can tell the pilot what to do."""

from django.contrib.auth.models import Group, User
from django.db.models import signals

from app.test import TestCase
from groups.helpers.feature_access import (
    clear_feature_cache,
    feature_denial_reason,
    require_feature,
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

# Affiliation scope, refused while on leave or alumni.
AFFILIATION_FEATURE = "fleets.create"
# Tribe membership scope: an affiliation alone never passes it.
TRIBE_FEATURE = "help_tickets.manage"


class FeatureDenialReasonTestCase(TestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        clear_feature_cache()
        SyncCommand().handle()
        self.alliance = AffiliationType.objects.create(
            name="Alliance",
            group=Group.objects.create(name="Alliance Test"),
            priority=10,
            default=False,
        )
        PilotFeature.objects.get(code=AFFILIATION_FEATURE).affiliations.set(
            [self.alliance]
        )
        clear_feature_cache()

    def tearDown(self):
        clear_feature_cache()

    def _member(self, username, status=None):
        user = User.objects.create_user(username=username)
        UserAffiliation.objects.create(user=user, affiliation=self.alliance)
        if status:
            UserCommunityStatus.objects.create(user=user, status=status)
        return user

    def test_on_leave(self):
        user = self._member("leave", UserCommunityStatus.STATUS_ON_LEAVE)
        self.assertEqual(
            feature_denial_reason(user, AFFILIATION_FEATURE), "on_leave"
        )

    def test_alumni(self):
        user = self._member("alumni", UserCommunityStatus.STATUS_ALUMNI)
        self.assertEqual(
            feature_denial_reason(user, AFFILIATION_FEATURE), "alumni"
        )

    def test_inactive_account_wins_over_status(self):
        user = self._member("gone", UserCommunityStatus.STATUS_ON_LEAVE)
        user.is_active = False
        user.save()
        self.assertEqual(
            feature_denial_reason(user, AFFILIATION_FEATURE),
            "account_inactive",
        )

    def test_no_affiliation(self):
        user = User.objects.create_user(username="guest")
        self.assertEqual(
            feature_denial_reason(user, AFFILIATION_FEATURE), "affiliation"
        )

    def test_trial_member_outside_tribe_is_not_eligible(self):
        # Trial is not a paused status: the pilot just isn't in the group.
        user = self._member("trial", UserCommunityStatus.STATUS_TRIAL)
        self.assertEqual(
            feature_denial_reason(user, TRIBE_FEATURE), "not_eligible"
        )

    def test_on_leave_pilot_who_would_still_be_refused_is_not_told_leave(self):
        # Back to active they'd still be outside the tribe group, so
        # sending them to their CEO wouldn't help.
        user = self._member("leave_out", UserCommunityStatus.STATUS_ON_LEAVE)
        self.assertEqual(
            feature_denial_reason(user, TRIBE_FEATURE), "not_eligible"
        )

    def test_on_leave_without_affiliation_is_told_affiliation(self):
        user = User.objects.create_user(username="leave_guest")
        UserCommunityStatus.objects.create(
            user=user, status=UserCommunityStatus.STATUS_ON_LEAVE
        )
        self.assertEqual(
            feature_denial_reason(user, AFFILIATION_FEATURE), "affiliation"
        )

    def test_status_the_feature_allows_is_not_the_reason(self):
        # tasks.manage stays open on leave, so leave isn't why it's refused.
        user = self._member("leave2", UserCommunityStatus.STATUS_ON_LEAVE)
        self.assertNotEqual(
            feature_denial_reason(user, "tasks.manage"), "on_leave"
        )

    def test_require_feature_body_carries_reason(self):
        user = self._member("leave3", UserCommunityStatus.STATUS_ON_LEAVE)
        status, body = require_feature(user, AFFILIATION_FEATURE)
        self.assertEqual(status, 403)
        self.assertEqual(
            body,
            {
                "detail": "feature_denied",
                "feature": AFFILIATION_FEATURE,
                "reason": "on_leave",
            },
        )

    def test_endpoint_403_keeps_feature_and_reason(self):
        # The endpoint declares 403: ErrorResponse; the schema must not
        # drop the reason on the way out.
        UserAffiliation.objects.create(
            user=self.user, affiliation=self.alliance
        )
        UserCommunityStatus.objects.create(
            user=self.user, status=UserCommunityStatus.STATUS_ON_LEAVE
        )
        response = self.client.get(
            "/api/fleets/audiences",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)
        body = response.json()
        self.assertEqual(body["detail"], "feature_denied")
        self.assertEqual(body["feature"], AFFILIATION_FEATURE)
        self.assertEqual(body["reason"], "on_leave")

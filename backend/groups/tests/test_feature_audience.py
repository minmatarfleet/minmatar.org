"""The shared "Who can see it" setting, on Freight's Ships tab."""

from django.contrib.auth.models import Group, Permission, User
from django.db import connection
from django.db.models import signals
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from audit.models import AuditEntry
from eveonline.models import EveCharacter, EvePlayer
from freight.models import FreightChangeLog
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
    feature_denial_reason,
    get_user_feature_codes,
)
from groups.helpers.feature_audience import read_audience
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import (
    AffiliationType,
    FeatureAudience,
    FeatureAudiencePilot,
    UserAffiliation,
    UserCommunityStatus,
)

CODE = "freight.ships"
URL = f"/api/features/{CODE}/audience"


class FeatureAudienceTestCase(TestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        self.alliance = self._affiliation("Alliance", 10)
        self.associate = self._affiliation("Associate", 5)
        SyncCommand().handle()
        clear_feature_cache()
        self.next_character = 9001
        self.pilot = self._pilot("Halla Brekk")
        self.other = self._pilot("Halvar Moen")
        self.outsider = self._pilot("Halfdan Out", self.associate)
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="freight",
                codename="change_evefreightroute",
            )
        )

    def tearDown(self):
        clear_feature_cache()
        super().tearDown()

    def _affiliation(self, name, priority):
        return AffiliationType.objects.create(
            name=name,
            group=Group.objects.create(name=f"{name} Group"),
            priority=priority,
            default=False,
        )

    def _character(self, user, name):
        self.next_character += 1
        return EveCharacter.objects.create(
            character_id=self.next_character, character_name=name, user=user
        )

    def _pilot(self, name, affiliation=None):
        user = User.objects.create_user(username=name.replace(" ", "_"))
        UserAffiliation.objects.create(
            user=user, affiliation=affiliation or self.alliance
        )
        EvePlayer.objects.update_or_create(
            user=user,
            defaults={
                "nickname": name,
                "primary_character": self._character(user, name),
            },
        )
        return user

    def _call(self, method, url, data=None):
        return getattr(self.client, method)(
            url,
            data=data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def _add(self, user):
        return self._call("post", f"{URL}/pilots", {"user_id": user.pk})

    def _find(self, query):
        response = self.client.get(
            f"{URL}/candidates",
            {"q": query},
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        return [row["character_name"] for row in response.json()]

    def _sees(self, user):
        fresh = User.objects.get(pk=user.pk)
        allowed = can_use_feature(fresh, CODE)
        self.assertEqual(CODE in get_user_feature_codes(fresh), allowed)
        return allowed

    def test_starts_closed_with_an_empty_list(self):
        response = self._call("get", URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"code": CODE, "audience": "added", "pilots": []}
        )
        self.assertFalse(self._sees(self.pilot))

    def test_managers_and_superusers_always_see_it(self):
        self.assertTrue(self._sees(self.user))
        root = User.objects.create_superuser(username="root")
        self.assertTrue(self._sees(root))

    def test_added_pilot_sees_it_at_once_and_loses_it_when_removed(self):
        response = self._add(self.pilot)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["character_name"] for row in response.json()["pilots"]],
            ["Halla Brekk"],
        )
        self.assertTrue(self._sees(self.pilot))
        self.assertFalse(self._sees(self.other))
        response = self._call("delete", f"{URL}/pilots/{self.pilot.pk}")
        self.assertEqual(response.json()["pilots"], [])
        self.assertFalse(self._sees(self.pilot))

    def test_everyone_opens_the_alliance_only_and_keeps_the_list(self):
        self._add(self.pilot)
        response = self._call("patch", URL, {"audience": "alliance"})
        self.assertEqual(response.json()["audience"], "alliance")
        self.assertEqual(len(response.json()["pilots"]), 1)
        self.assertTrue(self._sees(self.other))
        self.assertFalse(self._sees(self.outsider))
        self._call("patch", URL, {"audience": "added"})
        self.assertTrue(self._sees(self.pilot))
        self.assertFalse(self._sees(self.other))

    def test_listed_pilot_who_leaves_or_goes_on_leave_loses_it(self):
        self._add(self.pilot)
        UserCommunityStatus.objects.update_or_create(
            user=self.pilot,
            defaults={"status": UserCommunityStatus.STATUS_ON_LEAVE},
        )
        self.assertFalse(self._sees(self.pilot))
        UserCommunityStatus.objects.filter(user=self.pilot).delete()
        self.assertTrue(self._sees(self.pilot))
        UserAffiliation.objects.filter(user=self.pilot).delete()
        self.assertFalse(self._sees(self.pilot))

    def test_denial_reasons(self):
        self.assertEqual(
            feature_denial_reason(self.pilot, CODE), "not_eligible"
        )
        self.assertEqual(
            feature_denial_reason(self.outsider, CODE), "affiliation"
        )

    def test_only_alliance_pilots_can_be_added(self):
        for user_id in (self.outsider.pk, 999999):
            response = self._call(
                "post", f"{URL}/pilots", {"user_id": user_id}
            )
            self.assertEqual(response.status_code, 400)
        self.assertFalse(FeatureAudiencePilot.objects.exists())

    def test_search_finds_alliance_pilots_not_yet_added(self):
        self.assertEqual(self._find("hal"), ["Halla Brekk", "Halvar Moen"])
        self._add(self.pilot)
        self.assertEqual(self._find("hal"), ["Halvar Moen"])
        self.assertEqual(self._find("h"), [])

    def test_search_never_shows_an_alt(self):
        self._character(self.other, "Halvar Alt")
        self.assertEqual(self._find("halvar"), ["Halvar Moen"])

    def test_pilot_without_a_main_is_found_once(self):
        EvePlayer.objects.filter(user=self.other).update(
            primary_character=None
        )
        self._character(self.other, "Halvar Zed")
        self.assertEqual(self._find("halvar"), ["Halvar Moen"])

    def test_other_pilots_cannot_read_or_change_it(self):
        self.user.user_permissions.clear()
        calls = (
            ("get", URL, None),
            ("get", f"{URL}/candidates?q=hal", None),
            ("patch", URL, {"audience": "alliance"}),
            ("post", f"{URL}/pilots", {"user_id": self.pilot.pk}),
            ("delete", f"{URL}/pilots/{self.pilot.pk}", None),
        )
        for method, url, data in calls:
            with self.subTest(method=method, url=url):
                self.assertEqual(
                    self._call(method, url, data).status_code, 403
                )
        self.assertFalse(FeatureAudience.objects.exists())

    def test_only_audience_features_have_the_setting(self):
        for code in ("freight.manage", "no.such.feature"):
            response = self._call("get", f"/api/features/{code}/audience")
            self.assertEqual(response.status_code, 404)

    def test_an_unknown_audience_is_refused(self):
        response = self._call("patch", URL, {"audience": "public"})
        self.assertEqual(response.status_code, 422)

    def test_reading_the_list_costs_the_same_for_any_length(self):
        row = FeatureAudience.objects.create(code=CODE)
        FeatureAudiencePilot.objects.create(audience=row, user=self.pilot)
        with CaptureQueriesContext(connection) as one:
            read_audience(CODE)
        FeatureAudiencePilot.objects.create(audience=row, user=self.other)
        with self.assertNumQueries(len(one)):
            self.assertEqual(len(read_audience(CODE)["pilots"]), 2)

    def test_changes_are_logged_once(self):
        self._add(self.pilot)
        self._add(self.pilot)
        self._call("patch", URL, {"audience": "alliance"})
        self._call("patch", URL, {"audience": "alliance"})
        self._call("delete", f"{URL}/pilots/{self.pilot.pk}")
        self._call("delete", f"{URL}/pilots/{self.pilot.pk}")
        rows = FreightChangeLog.objects.order_by("pk").values_list(
            "user", "target_label", "field", "old_value", "new_value"
        )
        who = (self.user.pk, "Who can see Ships")
        self.assertEqual(
            list(rows),
            [
                (*who, "pilot", "", "Halla Brekk"),
                (
                    *who,
                    "audience",
                    "Only added pilots",
                    "Everyone in the alliance",
                ),
                (*who, "pilot", "Halla Brekk", ""),
            ],
        )
        self.assertEqual(
            AuditEntry.objects.filter(summary__startswith=CODE).count(), 3
        )

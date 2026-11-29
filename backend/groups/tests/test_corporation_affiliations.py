"""Set a corporation's affiliation from the site (#3004)."""

from django.contrib.auth.models import Group, Permission
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext

from eveonline.models import EveAlliance, EveCorporation
from groups.helpers.corporation_affiliations import (
    can_manage_corporation_affiliations,
    set_listed,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncFeatures,
)
from groups.models import (
    AffiliationType,
    CorporationAffiliationChange,
    EveCorporationGroup,
)
from tribes.tests.test_chief_volunteers import (  # noqa: F401  # pylint: disable=unused-import
    _auth,
    _pilot,
    setUpModule,
)


def _url(corporation_id, affiliation_id=None):
    url = f"/api/eveonline/corporations/corporations/{corporation_id}/affiliations"
    return f"{url}/{affiliation_id}" if affiliation_id else url


def _type(name, priority, default=False):
    return AffiliationType.objects.create(
        name=name,
        group=Group.objects.create(name=name),
        priority=priority,
        default=default,
    )


class CorporationAffiliationsTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.people_team = Group.objects.create(name="People Team")
        clear_feature_cache()
        SyncFeatures().handle()
        clear_feature_cache()
        self.manager = _pilot("people", 94001, "People Pilot")
        self.manager.groups.add(self.people_team)
        self.pilot = _pilot("plain", 94002, "Plain Pilot")
        clear_feature_cache()

        self.alliance_type = _type("Alliance", 30)
        self.associate = _type("Associate", 20)
        self.guest = _type("Guest", 1, default=True)
        self.fleet = EveAlliance.objects.create(alliance_id=99011978, name="F")
        self.alliance_type.alliances.add(self.fleet)
        self.corp = EveCorporation.objects.create(
            corporation_id=98000001, name="Some Corp", ticker="SOME"
        )

    def _get(self, user):
        return self.client.get(_url(self.corp.corporation_id), **_auth(user))

    # Access

    def test_people_team_superusers_and_the_admin_permission_manage(self):
        self.assertTrue(can_manage_corporation_affiliations(self.manager))
        self.assertFalse(can_manage_corporation_affiliations(self.pilot))
        editor = _pilot("editor", 94003, "Admin Editor")
        editor.user_permissions.add(
            Permission.objects.get(codename="change_affiliationtype")
        )
        self.assertTrue(can_manage_corporation_affiliations(editor))
        admin = _pilot("root", 94004, "Root")
        admin.is_superuser = True
        admin.save()
        self.assertTrue(can_manage_corporation_affiliations(admin))

    def test_plain_pilots_are_refused_and_nothing_changes(self):
        self.assertEqual(self._get(self.pilot).status_code, 403)
        for method in ("put", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(
                    _url(self.corp.corporation_id, self.associate.pk),
                    **_auth(self.pilot),
                )
                self.assertEqual(response.status_code, 403)
        self.assertFalse(self.associate.corporations.exists())
        self.assertFalse(CorporationAffiliationChange.objects.exists())

    def test_anonymous_is_refused(self):
        response = self.client.get(_url(self.corp.corporation_id))
        self.assertEqual(response.status_code, 401)

    def test_unknown_corporation_or_type_is_404(self):
        self.assertEqual(
            self.client.get(_url(1), **_auth(self.manager)).status_code, 404
        )
        response = self.client.put(
            _url(self.corp.corporation_id, 999999), **_auth(self.manager)
        )
        self.assertEqual(response.status_code, 404)

    # Reading

    def test_lists_types_by_priority_with_how_the_corp_matches(self):
        body = self._get(self.manager).json()
        self.assertEqual(
            [(a["name"], a["listed"], a["via"]) for a in body["affiliations"]],
            [
                ("Alliance", False, None),
                ("Associate", False, None),
                ("Guest", False, "default"),
            ],
        )
        self.assertEqual(body["effective_affiliation"], "Guest")
        self.assertEqual(body["type"], "public")
        self.assertEqual(body["history"], [])

        self.corp.alliance = self.fleet
        self.corp.save()
        body = self._get(self.manager).json()
        self.assertEqual(body["affiliations"][0]["via"], "alliance")
        self.assertEqual(body["effective_affiliation"], "Alliance")

    def test_lists_the_generated_corporation_groups(self):
        EveCorporationGroup.objects.create(
            corporation=self.corp,
            group=Group.objects.create(name="Corp SOME"),
            group_type=EveCorporationGroup.GROUP_TYPE_MEMBER,
        )
        body = self._get(self.manager).json()
        self.assertEqual(
            body["corporation_groups"],
            [{"name": "Corp SOME", "group_type": "member"}],
        )

    # Changing

    def test_put_lists_the_corp_and_records_who_did_it(self):
        response = self.client.put(
            _url(self.corp.corporation_id, self.associate.pk),
            **_auth(self.manager),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            self.associate.corporations.filter(pk=self.corp.pk).exists()
        )
        body = response.json()
        self.assertEqual(body["effective_affiliation"], "Associate")
        associate = body["affiliations"][1]
        self.assertEqual(
            (associate["listed"], associate["via"]), (True, "corporation")
        )
        self.assertEqual(len(body["history"]), 1)
        self.assertEqual(body["history"][0]["action"], "added")
        self.assertEqual(body["history"][0]["affiliation_name"], "Associate")
        self.assertEqual(body["history"][0]["changed_by"], "People Pilot")

    def test_delete_takes_it_off_and_records_it(self):
        self.associate.corporations.add(self.corp)
        response = self.client.delete(
            _url(self.corp.corporation_id, self.associate.pk),
            **_auth(self.manager),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.associate.corporations.exists())
        self.assertEqual(response.json()["history"][0]["action"], "removed")

    def test_a_repeated_call_changes_nothing_and_writes_no_history(self):
        self.assertTrue(
            set_listed(self.corp, self.associate, True, self.manager)
        )
        self.assertFalse(
            set_listed(self.corp, self.associate, True, self.manager)
        )
        self.assertFalse(
            set_listed(self.corp, self.guest, False, self.manager)
        )
        self.assertEqual(CorporationAffiliationChange.objects.count(), 1)

    def test_history_survives_the_type_being_deleted(self):
        set_listed(self.corp, self.associate, True, self.manager)
        self.associate.delete()
        body = self._get(self.manager).json()
        self.assertEqual(body["history"][0]["affiliation_name"], "Associate")

    def test_reading_takes_a_fixed_number_of_queries(self):
        self._get(self.manager)  # warm the feature cache
        with CaptureQueriesContext(connection) as before:
            self._get(self.manager)
        for i in range(5):
            _type(f"Extra {i}", 100 + i)
        with self.assertNumQueries(len(before.captured_queries)):
            self._get(self.manager)

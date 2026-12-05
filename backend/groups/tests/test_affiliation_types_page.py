"""The affiliation types page API and its impact preview (#3004)."""

from django.contrib.auth.models import Group
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext

from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCorporation,
    EvePlayer,
)
from groups.helpers.corporation_affiliations import set_listed
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncFeatures,
)
from groups.models import (
    AffiliationType,
    UserAffiliation,
    UserCommunityStatus,
)
from groups.tasks import update_affiliation
from tribes.tests.test_chief_volunteers import (  # noqa: F401  # pylint: disable=unused-import
    _auth,
    _pilot,
    setUpModule,
)

BASE = "/api/eveonline/corporations/affiliation-types"
CORP_ID = 98000001
OTHER_CORP_ID = 98000002


def _type(name, priority, default=False, requires_trial=False):
    return AffiliationType.objects.create(
        name=name,
        group=Group.objects.create(name=name),
        priority=priority,
        default=default,
        requires_trial=requires_trial,
    )


class AffiliationTypesPageTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        people_team = Group.objects.create(name="People Team")
        clear_feature_cache()
        SyncFeatures().handle()
        clear_feature_cache()
        self.manager = _pilot("people", 94001, "People Pilot")
        self.manager.groups.add(people_team)
        self.plain = _pilot("plain", 94002, "Plain Pilot")
        clear_feature_cache()

        self.vip = _type("Veterans", 40)
        self.alliance_type = _type("Alliance", 30, requires_trial=True)
        self.associate = _type("Associate", 20)
        self.guest = _type("Guest", 1, default=True)
        self.fleet = EveAlliance.objects.create(alliance_id=99011978, name="F")
        self.associate.alliances.add(self.fleet)
        self.corp = EveCorporation.objects.create(
            corporation_id=CORP_ID, name="Some Corp", ticker="SOME"
        )
        self.other = EveCorporation.objects.create(
            corporation_id=OTHER_CORP_ID, name="Other Corp", ticker="OTHR"
        )

    def _member(self, name, character_id, alliance=False, main=True):
        user = _pilot(name, character_id, name)
        character = EveCharacter.objects.get(character_id=character_id)
        character.corporation_id = CORP_ID
        if alliance:
            character.alliance_id = self.fleet.alliance_id
        character.save()
        if not main:
            EvePlayer.objects.filter(user=user).delete()
        return user

    def _seed_pilots(self):
        """One pilot on every path the resolution can take."""
        users = {
            "plain_guest": self._member("a", 95001),
            "by_alliance": self._member("b", 95002, alliance=True),
            "named": self._member("c", 95003),
            "trial": self._member("d", 95004),
            "on_leave": self._member("e", 95005, alliance=True),
            "no_main": self._member("f", 95006, main=False),
        }
        self.vip.characters.add(EveCharacter.objects.get(character_id=95003))
        return users

    def _settle(self, users):
        for user in users.values():
            update_affiliation(user.pk)

    def _types_of(self, users):
        return {
            key: str(row.affiliation) if row else None
            for key, user in users.items()
            for row in [UserAffiliation.objects.filter(user=user).first()]
        }

    def _statuses(self, users):
        return {
            key: getattr(
                UserCommunityStatus.objects.filter(user=user).first(),
                "status",
                None,
            )
            for key, user in users.items()
        }

    def _impact(self, affiliation, action, user=None):
        return self.client.get(
            f"{BASE}/{affiliation.pk}/impact"
            f"?corporation_id={CORP_ID}&action={action}",
            **_auth(user or self.manager),
        )

    @staticmethod
    def _expected_moves(before, after):
        moves = {}
        for key, old in before.items():
            if old != after[key]:
                pair = (old, after[key])
                moves[pair] = moves.get(pair, 0) + 1
        return moves

    def _assert_matches_reality(self, users, preview, before, statuses):
        after = self._types_of(users)
        moves = {
            (m["from_type"], m["to_type"]): m["count"]
            for m in preview["moves"]
        }
        # A pilot with no main has no stored affiliation until the update.
        self.assertEqual(moves, self._expected_moves(before, after))
        self.assertEqual(preview["pilots"], len(users))
        self.assertEqual(
            sum(k["count"] for k in preview["keeps"]),
            len(users) - sum(moves.values()),
        )
        now = self._statuses(users)

        def ended(status):
            return sum(
                1
                for key in users
                if statuses[key] == status and now[key] == "active"
            )

        self.assertEqual(preview["trials_ending"], ended("trial"))
        self.assertEqual(preview["leave_ending"], ended("on_leave"))
        self.assertEqual(
            preview["trials_starting"],
            sum(
                1
                for key in users
                if statuses[key] is None and now[key] == "trial"
            ),
        )

    def test_the_add_preview_matches_what_the_update_then_does(self):
        users = self._seed_pilots()
        self._settle(users)
        before = self._types_of(users)
        statuses = self._statuses(users)

        preview = self._impact(self.alliance_type, "add").json()
        set_listed(self.corp, self.alliance_type, True, self.manager)
        self._settle(users)

        self._assert_matches_reality(users, preview, before, statuses)
        self.assertGreater(preview["trials_starting"], 0)

    def test_the_remove_preview_matches_what_the_update_then_does(self):
        users = self._seed_pilots()
        set_listed(self.corp, self.alliance_type, True, self.manager)
        self._settle(users)
        UserCommunityStatus.objects.update_or_create(
            user=users["on_leave"], defaults={"status": "on_leave"}
        )
        UserCommunityStatus.objects.update_or_create(
            user=users["plain_guest"], defaults={"status": "active"}
        )
        before = self._types_of(users)
        statuses = self._statuses(users)

        preview = self._impact(self.alliance_type, "remove").json()
        set_listed(self.corp, self.alliance_type, False, self.manager)
        self._settle(users)

        self._assert_matches_reality(users, preview, before, statuses)
        self.assertGreater(preview["trials_ending"], 0)
        self.assertEqual(preview["leave_ending"], 1)
        self.assertIn(
            {"affiliation": "Veterans", "via": "character", "count": 1},
            preview["keeps"],
        )

    def test_adding_says_how_a_keeper_holds_the_type_today(self):
        self._member("b", 95002, alliance=True)
        preview = self._impact(self.associate, "add").json()
        self.assertEqual(
            preview["keeps"],
            [{"affiliation": "Associate", "via": "alliance", "count": 1}],
        )

    def test_a_pilot_who_matches_no_type_is_left_with_none(self):
        self.guest.delete()
        users = {"a": self._member("a", 95001)}
        set_listed(self.corp, self.associate, True, self.manager)
        self._settle(users)
        self.assertEqual(self._types_of(users), {"a": "Associate"})

        preview = self._impact(self.associate, "remove").json()
        set_listed(self.corp, self.associate, False, self.manager)
        self._settle(users)

        self.assertEqual(self._types_of(users), {"a": None})
        self.assertEqual(
            preview["moves"],
            [{"from_type": "Associate", "to_type": None, "count": 1}],
        )

    def test_the_preview_writes_nothing(self):
        self._seed_pilots()
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(
                self._impact(self.alliance_type, "add").status_code, 200
            )
        writes = [
            q["sql"]
            for q in queries.captured_queries
            if q["sql"].split()[0].upper() in ("INSERT", "UPDATE", "DELETE")
        ]
        self.assertEqual(writes, [])
        self.assertFalse(self.alliance_type.corporations.exists())

    def test_the_preview_queries_do_not_grow_with_pilots(self):
        self._member("a", 95001)
        self._impact(self.alliance_type, "add")
        with CaptureQueriesContext(connection) as one:
            self._impact(self.alliance_type, "add")
        for index in range(2, 6):
            self._member(f"p{index}", 95000 + index)
        with CaptureQueriesContext(connection) as five:
            self._impact(self.alliance_type, "add")
        self.assertEqual(len(five), len(one))

    def test_the_preview_queries_do_not_grow_with_types(self):
        self._member("a", 95001)
        self._impact(self.alliance_type, "add")
        with CaptureQueriesContext(connection) as few:
            self._impact(self.alliance_type, "add")
        _type("Militia", 10)
        _type("Mercenary", 5)
        with CaptureQueriesContext(connection) as more:
            self._impact(self.alliance_type, "add")
        self.assertEqual(len(more), len(few))

    def test_the_list_counts_each_types_corporations(self):
        set_listed(self.corp, self.alliance_type, True, self.manager)
        body = self.client.get(BASE, **_auth(self.manager)).json()
        self.assertEqual(
            [(t["name"], t["corporation_count"]) for t in body],
            [("Veterans", 0), ("Alliance", 1), ("Associate", 0), ("Guest", 0)],
        )
        self.assertTrue(body[3]["default"])

    def test_a_type_lists_its_corporations_pilots_and_changes(self):
        self._member("a", 95001)
        self._member("f", 95006, main=False)
        set_listed(self.corp, self.associate, True, self.manager)
        body = self.client.get(
            f"{BASE}/{self.associate.pk}", **_auth(self.manager)
        ).json()
        self.assertEqual(
            body["corporations"],
            [
                {
                    "corporation_id": CORP_ID,
                    "name": "Some Corp",
                    "ticker": "SOME",
                    "registered_pilots": 2,
                }
            ],
        )
        self.assertEqual(
            (
                body["alliance_count"],
                body["faction_count"],
                body["pilot_count"],
            ),
            (1, 0, 0),
        )
        change = body["history"][0]
        self.assertEqual(
            (
                change["corporation_name"],
                change["action"],
                change["changed_by"],
            ),
            ("Some Corp", "added", "People Pilot"),
        )

    def test_list_queries_do_not_grow_with_rows(self):
        set_listed(self.corp, self.associate, True, self.manager)
        detail = f"{BASE}/{self.associate.pk}"
        counts = {}
        for url in (BASE, detail):
            self.client.get(url, **_auth(self.manager))
            with CaptureQueriesContext(connection) as queries:
                self.client.get(url, **_auth(self.manager))
            counts[url] = len(queries)
        set_listed(self.other, self.associate, True, self.manager)
        _type("Militia", 10)
        for url, count in counts.items():
            with CaptureQueriesContext(connection) as queries:
                self.client.get(url, **_auth(self.manager))
            self.assertEqual(len(queries), count, url)

    def test_search_finds_corporations_not_yet_on_the_list(self):
        set_listed(self.corp, self.associate, True, self.manager)
        url = f"{BASE}/{self.associate.pk}/corporation-search"
        found = self.client.get(f"{url}?q=corp", **_auth(self.manager)).json()
        self.assertEqual([c["name"] for c in found], ["Other Corp"])
        by_ticker = self.client.get(f"{url}?q=othr", **_auth(self.manager))
        self.assertEqual(len(by_ticker.json()), 1)
        short = self.client.get(f"{url}?q=o", **_auth(self.manager))
        self.assertEqual(short.json(), [])

    def test_only_affiliation_managers_read_any_of_it(self):
        pk = self.associate.pk
        for url in (
            BASE,
            f"{BASE}/{pk}",
            f"{BASE}/{pk}/corporation-search?q=corp",
            f"{BASE}/{pk}/impact?corporation_id={CORP_ID}&action=add",
        ):
            self.assertEqual(
                self.client.get(url, **_auth(self.plain)).status_code, 403, url
            )

    def test_unknown_type_or_corporation_is_not_found(self):
        auth = _auth(self.manager)
        for url in (
            f"{BASE}/999999",
            f"{BASE}/999999/corporation-search?q=corp",
            f"{BASE}/999999/impact?corporation_id={CORP_ID}&action=add",
            f"{BASE}/{self.guest.pk}/impact?corporation_id=1&action=add",
        ):
            self.assertEqual(
                self.client.get(url, **auth).status_code, 404, url
            )

"""Battle reports at /api/brs (#3570)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission, User
from django.db import OperationalError
from django.db.models import signals
from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone
from eveuniverse.models import (
    EveConstellation,
    EveRegion,
    EveSolarSystem,
)

from app.test import TestCase
from app.testing import make_token
from battlereports.models import BattleReport, BattleReportStatus
from battlereports.services import build, report, sources
from fleets.test_battle_report import killmail
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import AffiliationType, UserAffiliation

BASE = "/api/brs"
DAL, LANTORN = 30002541, 30002540
FLEET = 99011978  # our alliance
THEM, THIRD = 99000500, 99000800


def names(ids):
    return {entity_id: f"Name-{entity_id}" for entity_id in ids}


def type_names(ids):
    return {type_id: f"Ship-{type_id}" for type_id in ids}


def systems():
    region = EveRegion.objects.create(id=10000048, name="Placid")
    constellation = EveConstellation.objects.create(
        id=20000001, name="C", eve_region=region
    )
    for system_id, name in ((DAL, "Dal"), (LANTORN, "Lantorn")):
        EveSolarSystem.objects.create(
            id=system_id,
            name=name,
            eve_constellation=constellation,
            security_status=0.1,
        )


def member(user):
    affiliation = AffiliationType.objects.filter(name="Alliance").first()
    if affiliation is None:
        affiliation = AffiliationType.objects.create(
            name="Alliance",
            group=Group.objects.create(name="Alliance BR"),
            priority=10,
        )
    UserAffiliation.objects.create(user=user, affiliation=affiliation)
    user.user_permissions.add(Permission.objects.get(codename="view_evefleet"))


class ParseKillmailsTests(SimpleTestCase):
    def test_reads_ids_and_links(self):
        self.assertEqual(
            sources.parse_killmails(
                "131234567\n"
                "https://zkillboard.com/kill/131234568/\n"
                "131234569, 131234567\n"
                "https://esi.evetech.net/latest/killmails/131234570/abc/\n"
            ),
            [131234567, 131234568, 131234569, 131234570],
        )

    def test_names_the_line_it_cant_read(self):
        with self.assertRaisesMessage(sources.SourceError, "Line 2"):
            sources.parse_killmails("131234567\nnot a kill")


@patch("fleets.helpers.fights.collect.resolve_entity_names", names)
@patch("fleets.helpers.fights.battle.resolve_type_names", type_names)
class BattleReportApiTests(TestCase):
    def setUp(self):
        super().setUp()
        # Creating groups and affiliations would call Discord, as in
        # universe.tests.test_universe.
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        systems()
        member(self.user)
        self.client = Client()
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        self.now = timezone.now()
        self.start = self.now - timedelta(hours=2)

    def at(self, minutes):
        return self.start + timedelta(minutes=minutes)

    def fight(self):
        for index in range(4):
            killmail(
                900 + index,
                self.at(5 + index),
                (4000 + index, THEM),
                [(2001, FLEET), (2002, FLEET)],
                system=DAL,
            )
        killmail(910, self.at(10), (2003, FLEET), [(4100, THEM)], system=DAL)
        killmail(911, self.at(12), (4200, THEM), [(5000, THIRD)], system=DAL)

    def post(self, body, auth=None):
        return self.client.post(
            BASE,
            body,
            content_type="application/json",
            **(self.auth if auth is None else auth),
        )

    def create(self, **body):
        body.setdefault(
            "fights",
            [
                {
                    "systems": [DAL],
                    "start": self.at(0).isoformat(),
                    "end": self.at(30).isoformat(),
                }
            ],
        )
        with patch("battlereports.tasks.build_battle_report.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.post(body)
        self.assertEqual(response.status_code, 201, response.content)
        return BattleReport.objects.get(slug=response.json()["slug"])

    def built(self, **body):
        self.fight()
        created = self.create(**body)
        with patch.object(build, "backfill_system_window"):
            build.build(created, sleep_seconds=0)
        created.refresh_from_db()
        return created

    def test_members_create_and_the_build_snapshots_the_fight(self):
        created = self.built(title="Dal brawl")
        self.assertEqual(created.status, BattleReportStatus.READY)
        self.assertEqual(created.killmail_count, 6)
        self.assertEqual(created.names["systems"][str(DAL)], "Dal")

        body = self.client.get(f"{BASE}/{created.slug}").json()
        self.assertEqual(body["title"], "Dal brawl")
        self.assertEqual(len(body["killmails"]), 6)
        self.assertEqual(body["systems"], [{"id": DAL, "name": "Dal"}])
        ours = body["sides"][0]
        self.assertTrue(ours["ours"])
        self.assertEqual(ours["name"], f"Name-{FLEET}")
        self.assertEqual(ours["totals"]["ships_lost"], 1)
        self.assertGreaterEqual(len(body["sides"]), 2)

    def test_the_snapshot_survives_the_feed_purge(self):
        created = self.built()
        from feed.models import FeedKillmail  # pylint: disable=C0415

        FeedKillmail.objects.all().delete()
        with patch.object(build, "backfill_system_window"):
            build.build(created, sleep_seconds=0)
        created.refresh_from_db()
        self.assertEqual(created.killmail_count, 6)

    @override_settings(API_THROTTLE_DISABLED=False)
    def test_a_pilot_can_start_only_so_many_builds_a_day(self):
        from django.core.cache import cache  # pylint: disable=C0415

        cache.clear()
        self.addCleanup(cache.clear)
        with patch("battlereports.services.create.MAX_BUILDS_PER_DAY", 2):
            with patch("battlereports.services.create.MAX_BUILDING", 99):
                statuses = [
                    self.post({"killmails": "131234567"}).status_code
                    for _ in range(3)
                ]
        self.assertEqual([201, 201, 429], statuses)

    @override_settings(API_THROTTLE_DISABLED=False)
    def test_a_refused_report_does_not_use_up_the_day(self):
        from django.core.cache import cache  # pylint: disable=C0415

        cache.clear()
        self.addCleanup(cache.clear)
        with patch("battlereports.services.create.MAX_BUILDS_PER_DAY", 1):
            self.assertEqual(
                400, self.post({"killmails": "nonsense"}).status_code
            )
            self.assertEqual(
                201, self.post({"killmails": "131234567"}).status_code
            )

    @override_settings(API_THROTTLE_DISABLED=False)
    def test_a_cache_outage_does_not_stop_builds(self):
        with patch(
            "battlereports.services.create.cache.incr",
            side_effect=ConnectionError("cache down"),
        ):
            self.assertEqual(
                201, self.post({"killmails": "131234567"}).status_code
            )

    def test_non_members_cant_create(self):
        stranger = User.objects.create(username="stranger")
        response = self.post(
            {"killmails": "131234567"},
            auth={"HTTP_AUTHORIZATION": f"Bearer {make_token(stranger)}"},
        )
        self.assertEqual(response.status_code, 403)

    def test_rejects_windows_that_are_too_long_or_too_old(self):
        too_long = self.post(
            {
                "fights": [
                    {
                        "systems": [DAL],
                        "start": self.at(0).isoformat(),
                        "end": self.at(7 * 60).isoformat(),
                    }
                ]
            }
        )
        self.assertEqual(too_long.status_code, 400)
        old = self.now - timedelta(days=120)
        too_old = self.post(
            {
                "fights": [
                    {
                        "systems": [DAL],
                        "start": old.isoformat(),
                        "end": (old + timedelta(hours=1)).isoformat(),
                    }
                ]
            }
        )
        self.assertEqual(too_old.status_code, 400)
        self.assertIn("90 days", too_old.json()["detail"])

    def test_rejects_six_systems(self):
        response = self.post(
            {
                "fights": [
                    {
                        "systems": [DAL, LANTORN, 1, 2, 3, 4],
                        "start": self.at(0).isoformat(),
                        "end": self.at(30).isoformat(),
                    }
                ]
            }
        )
        self.assertEqual(response.status_code, 400)

    def test_creator_names_any_number_of_sides(self):
        created = self.built()
        response = self.client.patch(
            f"{BASE}/{created.slug}",
            {
                "sides": [
                    {"name": "Minmatar Fleet", "groups": [FLEET]},
                    {"name": "Them", "groups": [THEM]},
                    {"name": "Third party", "groups": [THIRD]},
                    {"name": "Nobody", "groups": []},
                ]
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body["custom_sides"])
        self.assertEqual(
            [side["name"] for side in body["sides"]],
            ["Minmatar Fleet", "Them", "Third party", "Nobody"],
        )
        third = body["sides"][2]
        self.assertEqual(third["totals"]["pilots"], 1)
        # The mail the third party shot counts as their kill.
        self.assertEqual(third["totals"]["isk_destroyed"], 10**7)

        reset = self.client.patch(
            f"{BASE}/{created.slug}",
            {"reset_sides": True},
            content_type="application/json",
            **self.auth,
        ).json()
        self.assertFalse(reset["custom_sides"])

    def test_creator_moves_one_group_and_the_rest_stay(self):
        created = self.built()
        before = self.client.get(f"{BASE}/{created.slug}", **self.auth).json()
        third_side = next(
            side["index"]
            for side in before["sides"]
            if THIRD in [group["id"] for group in side["groups"]]
        )
        target = 1 - third_side

        response = self.client.patch(
            f"{BASE}/{created.slug}",
            {"move": {"group": THIRD, "side": target}},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body["custom_sides"])
        groups = [[g["id"] for g in side["groups"]] for side in body["sides"]]
        self.assertIn(THIRD, groups[target])
        self.assertNotIn(THIRD, groups[third_side])
        self.assertIn(FLEET, groups[0])
        self.assertIn(THEM, groups[1])
        # The automatic names stay automatic: none was saved.
        created.refresh_from_db()
        self.assertTrue(all(side["name"] == "" for side in created.sides))

        renamed = self.client.patch(
            f"{BASE}/{created.slug}",
            {
                "title": "Dal brawl",
                "sides": [
                    {"name": "Us", "groups": groups[0]},
                    {"name": "Them", "groups": groups[1]},
                ],
            },
            content_type="application/json",
            **self.auth,
        ).json()
        self.assertEqual(renamed["title"], "Dal brawl")
        moved_back = self.client.patch(
            f"{BASE}/{created.slug}",
            {"move": {"group": THIRD, "side": third_side}},
            content_type="application/json",
            **self.auth,
        ).json()
        # A move keeps the names the creator gave.
        self.assertEqual(
            [side["name"] for side in moved_back["sides"]], ["Us", "Them"]
        )
        self.assertIn(
            THIRD,
            [g["id"] for g in moved_back["sides"][third_side]["groups"]],
        )

    def test_a_move_to_a_missing_side_or_group_is_refused(self):
        created = self.built()
        for move in ({"group": THIRD, "side": 9}, {"group": 123, "side": 0}):
            response = self.client.patch(
                f"{BASE}/{created.slug}",
                {"move": move},
                content_type="application/json",
                **self.auth,
            )
            self.assertEqual(response.status_code, 400, move)

    def test_names_the_region_and_links_the_fight_elsewhere(self):
        created = self.built()
        body = self.client.get(f"{BASE}/{created.slug}", **self.auth).json()
        self.assertEqual(body["region"], "Placid")
        self.assertTrue(
            body["brtools_url"].startswith(
                f"https://br.evetools.org/related/{DAL}/"
            )
        )
        self.assertTrue(
            body["zkill_url"].startswith("https://zkillboard.com/")
        )

    def test_only_the_creator_changes_it(self):
        created = self.built()
        other = User.objects.create(username="other")
        member(other)
        response = self.client.patch(
            f"{BASE}/{created.slug}",
            {"title": "Mine now"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(other)}",
        )
        self.assertEqual(response.status_code, 403)

    def test_members_only_reports_hide_from_strangers(self):
        created = self.built(visibility="members")
        self.assertEqual(
            self.client.get(f"{BASE}/{created.slug}").status_code, 403
        )
        stranger = User.objects.create(username="stranger")
        self.assertEqual(
            self.client.get(
                f"{BASE}/{created.slug}",
                HTTP_AUTHORIZATION=f"Bearer {make_token(stranger)}",
            ).status_code,
            404,
        )
        self.assertEqual(self.client.get(BASE).json(), [])
        self.assertEqual(len(self.client.get(BASE, **self.auth).json()), 1)

    def test_lists_mine_with_pending_reports(self):
        self.create()
        mine = self.client.get(f"{BASE}?mine=true", **self.auth).json()
        self.assertEqual([r["status"] for r in mine], ["pending"])
        self.assertEqual(self.client.get(BASE, **self.auth).json(), [])

    def rebuild(self, created):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"{BASE}/{created.slug}/rebuild", **self.auth
            )

    def test_rebuilds_wait_for_the_cooldown_and_the_running_build(self):
        created = self.built()
        with patch("battlereports.tasks.build_battle_report.delay") as delay:
            self.assertEqual(self.rebuild(created).status_code, 429)
            BattleReport.objects.filter(pk=created.pk).update(
                built_at=self.now - timedelta(hours=1)
            )
            self.assertEqual(self.rebuild(created).status_code, 200)
            self.assertEqual(self.rebuild(created).status_code, 429)
        delay.assert_called_once_with(created.id)

    def test_a_stalled_build_reads_failed_and_frees_the_slot(self):
        created = self.create()
        BattleReport.objects.filter(pk=created.pk).update(
            updated_at=self.now - timedelta(hours=7)
        )
        body = self.client.get(f"{BASE}/{created.slug}").json()
        self.assertEqual(body["status"], "failed")
        self.assertTrue(body["error"])
        from battlereports.services.create import (  # pylint: disable=C0415
            building_count,
        )

        self.assertEqual(building_count(self.user), 0)
        with patch("battlereports.tasks.build_battle_report.delay") as delay:
            self.assertEqual(self.rebuild(created).status_code, 200)
        delay.assert_called_once_with(created.id)

    def test_staff_with_the_manage_feature_change_any_report(self):
        created = self.built(visibility="members")
        other = User.objects.create_user("staffer")
        token = make_token(other)
        patch_body = {"title": "Renamed by staff"}
        refused = self.client.patch(
            f"{BASE}/{created.slug}",
            patch_body,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(refused.status_code, 404)
        other.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="battlereports",
                codename="change_battlereport",
            )
        )
        SyncCommand().handle()
        clear_feature_cache()
        allowed = self.client.patch(
            f"{BASE}/{created.slug}",
            patch_body,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(allowed.status_code, 200, allowed.content)

    def test_rejects_more_than_ten_systems_across_fights(self):
        constellation = EveSolarSystem.objects.get(id=DAL).eve_constellation
        extra = list(range(30090001, 30090011))
        for system_id in extra:
            EveSolarSystem.objects.create(
                id=system_id,
                name=f"S{system_id}",
                eve_constellation=constellation,
                security_status=0.1,
            )
        ids = [DAL, *extra]
        fights = [
            {
                "systems": ids[i : i + 4],
                "start": self.at(0).isoformat(),
                "end": self.at(30).isoformat(),
            }
            for i in (0, 4, 8)
        ]
        response = self.post({"fights": fights})
        self.assertEqual(response.status_code, 400)

    def test_a_spent_esi_budget_leaves_the_report_incomplete(self):
        self.fight()
        created = self.create(killmails="999001\n999002")
        with (
            patch.object(build, "backfill_system_window"),
            patch.object(build.esi_budget, "can_spend", return_value=False),
            patch.object(build, "_import_killmail") as imported,
        ):
            build.build(created, sleep_seconds=0)
        imported.assert_not_called()
        created.refresh_from_db()
        self.assertEqual(created.status, BattleReportStatus.READY)
        self.assertTrue(created.incomplete)

    def test_a_failed_zkill_walk_builds_from_the_feed_incomplete(self):
        self.fight()
        created = self.create()
        with patch.object(
            build,
            "backfill_system_window",
            side_effect=OperationalError("Deadlock found"),
        ):
            build.build(created, sleep_seconds=0)
        created.refresh_from_db()
        self.assertEqual(created.status, BattleReportStatus.READY)
        self.assertTrue(created.incomplete)
        self.assertEqual(created.killmail_count, 6)

    def test_rebuild_and_delete(self):
        created = self.built()
        BattleReport.objects.filter(pk=created.pk).update(
            built_at=self.now - timedelta(hours=1)
        )
        with patch("battlereports.tasks.build_battle_report.delay") as delay:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    f"{BASE}/{created.slug}/rebuild", **self.auth
                )
        self.assertEqual(response.json()["status"], "pending")
        delay.assert_called_once_with(created.id)
        self.assertEqual(
            self.client.delete(
                f"{BASE}/{created.slug}", **self.auth
            ).status_code,
            204,
        )
        self.assertEqual(
            self.client.get(f"{BASE}/{created.slug}").status_code, 404
        )

    def test_empty_window_fails_with_a_reason(self):
        created = self.create()
        with patch.object(build, "backfill_system_window"):
            build.build(created, sleep_seconds=0)
        created.refresh_from_db()
        self.assertEqual(created.status, BattleReportStatus.FAILED)
        self.assertEqual(created.error, build.NO_KILLMAILS)

    def test_an_edit_during_the_build_survives_it(self):
        self.fight()
        created = self.create()
        stale = BattleReport.objects.get(pk=created.pk)
        BattleReport.objects.filter(pk=created.pk).update(title="Renamed")
        with patch.object(build, "backfill_system_window"):
            build.build(stale, sleep_seconds=0)
        created.refresh_from_db()
        self.assertEqual(created.title, "Renamed")
        self.assertEqual(created.status, BattleReportStatus.READY)

    def test_a_crashed_build_fails_instead_of_building_forever(self):
        from battlereports.tasks import (  # pylint: disable=C0415
            build_battle_report,
        )

        created = self.create()
        with patch.object(build, "collect", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                build_battle_report(created.id)
        created.refresh_from_db()
        self.assertEqual(created.status, BattleReportStatus.FAILED)
        self.assertEqual(created.error, build.BUILD_FAILED)

    def test_a_title_edit_while_building_leaves_the_sides_automatic(self):
        self.fight()
        created = self.create()
        response = self.client.patch(
            f"{BASE}/{created.slug}",
            {"title": "Renamed"},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        stale = BattleReport.objects.get(pk=created.pk)
        with patch.object(build, "backfill_system_window"):
            build.build(stale, sleep_seconds=0)
        body = self.client.get(f"{BASE}/{created.slug}").json()
        self.assertFalse(body["custom_sides"])
        self.assertEqual(body["title"], "Renamed")
        self.assertNotIn("Side A", [side["name"] for side in body["sides"]])

    def test_profanity_in_titles_is_refused(self):
        response = self.post({"title": "fuck them", "killmails": "131234567"})
        self.assertEqual(response.status_code, 400)


class SideTeamTests(SimpleTestCase):
    def row(self, killmail_id, victim, attackers):
        return {
            "id": killmail_id,
            "t": "2026-12-01T10:00:00Z",
            "system": DAL,
            "ship": 587,
            "isk": 100,
            "pod": False,
            "n": len(attackers),
            "victim": {
                "character": victim[0],
                "corporation": 98000001,
                "alliance": victim[1],
            },
            "attackers": [
                [c, 98000002, a, 587, 10, i == 0]
                for i, (c, a) in enumerate(attackers)
            ],
        }

    def test_without_us_the_busiest_group_anchors_side_a(self):
        rows = [
            self.row(1, (1, THEM), [(2, THIRD), (3, THIRD)]),
            self.row(2, (4, THEM), [(2, THIRD)]),
        ]
        anchors = report.anchor_characters(rows)
        self.assertTrue(anchors)
        teams, _, count = report.side_teams(rows, None)
        self.assertNotEqual(teams[THEM], teams[THIRD])
        self.assertEqual(count, 2)

    def test_saved_sides_cap_unknown_groups_to_the_last_side(self):
        rows = [self.row(1, (1, THEM), [(2, THIRD), (3, FLEET)])]
        teams, _, count = report.side_teams(
            rows, [{"name": "Everyone", "groups": []}]
        )
        self.assertEqual(count, 1)
        self.assertEqual(set(teams.values()), {0})

    def stances(self, rows, saved=None):
        with patch(
            "fleets.helpers.fights.battle.resolve_type_names", type_names
        ):
            sides = report.report_sides(rows, {}, saved)[0]
        return [side["stance"] for side in sides]

    def test_the_side_we_fought_is_them_and_allies_are_not(self):
        # A campaign's report puts Allies second and the enemy third.
        saved = [
            {"name": "Minmatar Fleet", "groups": [FLEET]},
            {"name": "Allies", "groups": [THIRD]},
            {"name": "Enemy", "groups": [THEM]},
        ]
        rows = [
            self.row(1, (1, THEM), [(2, FLEET), (3, THIRD)]),
            self.row(2, (2, FLEET), [(1, THEM)]),
        ]
        self.assertEqual(self.stances(rows, saved), ["us", "other", "them"])

    def test_the_side_we_fought_most_is_them(self):
        saved = [
            {"name": "", "groups": [THIRD]},
            {"name": "", "groups": [THEM]},
            {"name": "", "groups": [FLEET]},
        ]
        rows = [
            self.row(1, (1, THEM), [(2, FLEET)]),
            self.row(2, (2, FLEET), [(1, THEM)]),
            self.row(3, (3, THIRD), [(2, FLEET)]),
        ]
        self.assertEqual(self.stances(rows, saved), ["other", "them", "us"])

    def test_no_side_is_ours_when_we_were_not_there(self):
        rows = [self.row(1, (1, THEM), [(3, THIRD)])]
        self.assertEqual(self.stances(rows), ["other", "other"])

    def test_associates_are_us_alone_but_never_them(self):
        associates = report.MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
        rows = [self.row(1, (1, THEM), [(2, associates)])]
        self.assertEqual(self.stances(rows), ["us", "them"])
        saved = [
            {"name": "", "groups": [associates]},
            {"name": "", "groups": [FLEET]},
        ]
        friendly_fire = [self.row(1, (1, associates), [(2, FLEET)])]
        self.assertEqual(self.stances(friendly_fire, saved), ["other", "us"])

"""After action reports written on the site (docs/fleets/after-action-reports.md)."""

import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from eveuniverse.models import (
    EveConstellation,
    EveRegion,
    EveSolarSystem,
)

from app.test import TestCase
from battlereports.models import BattleReport
from discord.models import DiscordUser
from eveonline.models import EveCharacter
from feed.helpers.fleet_pilots import invalidate_fleet_pilot_cache
from fleets.helpers import aar_post
from fleets.helpers.fights import timeline as fights
from fleets.models import (
    EveFleet,
    EveFleetAar,
    EveFleetAarImage,
    EveFleetInstance,
)
from fleets.test_fight_timeline import AMAMAKE, killmail, member
from fleets.tests import disconnect_fleet_signals
from publishing.storage import FakeStorage, use_storage
from publishing.tasks import sweep_orphan_files

THREAD = 555000111
JPEG = b"\xff\xd8\xff" + b"x" * 97


def refused(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


class FakeDiscord:  # pylint: disable=unused-argument
    """The #aars forum: what the bot made, edited and deleted."""

    def __init__(self):
        self.calls = []
        self.next_id = THREAD
        self.name = ""
        self.fail = {}

    def _call(self, kind, *details):
        self.calls.append((kind, *details))
        if self.fail.get(kind):
            raise self.fail[kind].pop(0)

    def _made(self):
        self.next_id += 1
        return MagicMock(json=lambda pk=self.next_id - 1: {"id": str(pk)})

    def kinds(self):
        return [call[0] for call in self.calls]

    def get_channel(self, channel_id):
        # The real client answers with the channel, not the response.
        return {"name": self.name, "flags": 0}

    def create_forum_post(
        self, channel_id, title, payload, files=(), applied_tags=()
    ):
        self._call("thread", payload, [name for name, _, _ in files])
        self.name = title
        return self._made()

    def create_message_with_files(self, channel_id, payload, files=()):
        self._call("message", payload, [name for name, _, _ in files])
        return self._made()

    def replace_message(self, channel_id, message_id, payload, files=()):
        self._call("edit", payload, [name for name, _, _ in files], message_id)

    def reopen_thread(self, thread_id, name=""):
        self._call("reopen", name)
        self.name = name or self.name

    def delete_message(self, channel_id, message_id):
        self._call("delete", message_id)


@override_settings(
    WEB_LINK_URL="https://my.minmatar.org",
    DISCORD_GUILD_ID=1041,
    PUBLISHING_B2_ENDPOINT="https://b2.test",
    PUBLISHING_B2_KEY_ID="key",
    PUBLISHING_B2_APPLICATION_KEY="secret",
    PUBLISHING_B2_BUCKET="bucket",
)
class AarTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        invalidate_fleet_pilot_cache()
        disconnect_fleet_signals()
        for target in (
            "fleets.helpers.fights.collect.resolve_entity_names",
            "feed.helpers.fleet_kills.resolve_character_names",
            "fleets.helpers.fights.timeline.lookup_evekill_battles",
        ):
            patcher = patch(target, lambda ids: {})
            patcher.start()
            self.addCleanup(patcher.stop)
        self.discord = FakeDiscord()
        patcher = patch(
            "fleets.helpers.aar_post.DiscordClient", lambda: self.discord
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.bucket = FakeStorage()
        context = use_storage(self.bucket)
        context.__enter__()  # pylint: disable=unnecessary-dunder-call
        self.addCleanup(context.__exit__, None, None, None)

        region = EveRegion.objects.create(id=10000030, name="Heimatar")
        constellation = EveConstellation.objects.create(
            id=20000370, name="Hed", eve_region=region
        )
        EveSolarSystem.objects.create(
            id=AMAMAKE,
            name="Amamake",
            eve_constellation=constellation,
            security_status=0.4,
        )

        self.make_superuser()
        # 23:30, so the fleet runs past midnight.
        self.start = (timezone.now() - timedelta(days=2)).replace(
            hour=23, minute=30, second=0, microsecond=0
        )
        self.end = self.start + timedelta(minutes=70)
        self.fleet = EveFleet.objects.create(
            start_time=self.start,
            type="strategic",
            status="complete",
            objective="Defend the Amamake ihub",
            created_by=self.user,
        )
        self.instance = EveFleetInstance.objects.create(
            id=77001, eve_fleet=self.fleet
        )
        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            start_time=self.start, end_time=self.end, last_updated=self.end
        )
        DiscordUser.objects.create(id=9001, discord_tag="fc", user=self.user)
        for pk, name in ((2001, "Ann"), (2002, "Ann Lee"), (2003, "Rurik")):
            row = member(self.instance, pk, self.start, self.end)
            type(row).objects.filter(pk=row.pk).update(character_name=name)
        pilot = User.objects.create_user("annlee")
        DiscordUser.objects.create(id=9002, discord_tag="annlee", user=pilot)
        EveCharacter.objects.create(
            character_id=2002, character_name="Ann Lee", user=pilot
        )

    def fight(self):
        for index in range(5):
            killmail(
                100 + index,
                self.start + timedelta(minutes=10 + index),
                victim=4000 + index,
                attackers=[2001, 2002, 5000 + index],
                system=AMAMAKE,
            )
        for index in range(4):
            killmail(
                200 + index,
                self.start + timedelta(minutes=45 + index),
                victim=2001 + index % 3,
                attackers=[6000, 6001],
                system=AMAMAKE,
            )
        fights.rebuild(self.fleet)

    def url(self, path=""):
        return f"/api/fleets/{self.fleet.id}/aar{path}"

    def auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def draft(self):
        return self.client.get(self.url("/draft"), **self.auth())

    def put(self, **body):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.put(
                self.url(),
                data=json.dumps({"prologue": "Why.", **body}),
                content_type="application/json",
                **self.auth(),
            )

    def post_json(self, path, body):
        with self.captureOnCommitCallbacks(execute=False):
            return self.client.post(
                self.url(path),
                data=json.dumps(body),
                content_type="application/json",
                **self.auth(),
            )

    def aar(self):
        return EveFleetAar.objects.get(eve_fleet=self.fleet)


class AarWritingTestCase(AarTestCase):
    def test_a_draft_starts_with_the_times_and_numbers(self):
        self.fight()
        body = self.draft().json()

        self.assertEqual(
            f"{self.start:%Y-%m-%d} Defend the Amamake ihub", body["title"]
        )
        self.assertEqual(
            [
                ("23:30", "3 pilots formed"),
                ("23:40", "Amamake, 5 killed, 0 lost"),
                ("00:15", "Amamake, 0 killed, 4 lost"),
            ],
            [(row["time"], row["label"]) for row in body["moments"]],
        )
        self.assertTrue(all(row["auto"] for row in body["moments"]))
        self.assertEqual(5, body["totals"]["ships_destroyed"])
        self.assertEqual(4, body["totals"]["ships_lost"])
        self.assertEqual(
            ["Ann", "Ann Lee", "Rurik"],
            [pilot["character_name"] for pilot in body["pilots"]],
        )
        self.assertFalse(EveFleetAar.objects.exists())

    def test_a_saved_draft_keeps_the_words_and_stays_private(self):
        self.fight()
        rows = self.draft().json()["moments"]
        rows[1]["text"] = "Caught their first wave."
        response = self.put(moments=rows, went_well=["Logi", " "])

        self.assertEqual(200, response.status_code)
        body = self.draft().json()
        self.assertEqual("Why.", body["prologue"])
        self.assertEqual(
            "Caught their first wave.", body["moments"][1]["text"]
        )
        self.assertEqual(
            "Amamake, 5 killed, 0 lost", body["moments"][1]["label"]
        )
        self.assertEqual(["Logi"], body["went_well"])
        self.assertIsNone(body["posted_at"])
        self.assertEqual(
            404, self.client.get(self.url(), **self.auth()).status_code
        )
        self.assertEqual([], self.discord.calls)

    def test_added_moments_sort_in_past_midnight(self):
        self.fight()
        rows = self.draft().json()["moments"] + [
            {"time": "00:05", "text": "Repaired."},
            {"time": "23:10", "text": "Early birds."},
            {"time": "00:20", "text": "  "},
        ]
        body = self.put(moments=rows).json()

        self.assertEqual(
            ["23:10", "23:30", "23:40", "00:05", "00:15"],
            [row["time"] for row in body["moments"]],
        )
        self.assertEqual("", body["moments"][3]["label"])
        self.assertFalse(body["moments"][3]["auto"])

    def test_the_numbers_follow_late_killmails(self):
        self.fight()
        self.put(moments=self.draft().json()["moments"])
        killmail(
            300,
            self.start + timedelta(minutes=12),
            victim=4100,
            attackers=[2001],
            system=AMAMAKE,
        )
        fights.rebuild(self.fleet)

        self.assertEqual(
            "Amamake, 6 killed, 0 lost",
            self.draft().json()["moments"][1]["label"],
        )

    def test_a_made_up_label_is_refused(self):
        rows = [{"time": "23:30", "auto": True, "at": "2020-01-01T00:00:00Z"}]
        body = self.put(moments=rows).json()

        self.assertNotIn("2020", json.dumps(body["moments"]))

    def test_only_managers_write_and_only_once_it_is_over(self):
        with patch(
            "fleets.endpoints.fleet.aar_access._fleet_manager",
            return_value=False,
        ):
            self.assertEqual(403, self.put().status_code)
            self.assertEqual(403, self.draft().status_code)

        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            end_time=None, last_updated=timezone.now()
        )
        response = self.put()
        self.assertEqual(400, response.status_code)
        self.assertIn("Close the fleet", response.json()["detail"])

    def test_a_viewer_without_access_reads_nothing(self):
        self.put(post=True)
        with patch(
            "fleets.endpoints.fleet.aar_access._fleet_authorized",
            return_value=False,
        ):
            response = self.client.get(self.url(), **self.auth())
        self.assertEqual(403, response.status_code)

    def test_posting_needs_a_prologue(self):
        response = self.put(prologue=" ", post=True)

        self.assertEqual(400, response.status_code)
        self.assertFalse(EveFleetAar.objects.exists())

    def test_a_draft_save_never_touches_a_posted_report(self):
        self.put(post=True)
        response = self.put(prologue="Half a sen", post=False)

        self.assertEqual(400, response.status_code)
        self.assertEqual("Why.", self.aar().prologue)

    def test_a_battle_report_of_the_chosen_fights(self):
        self.fight()
        rounds = self.client.get(
            f"/api/fleets/{self.fleet.id}/fights", **self.auth()
        ).json()["rounds"]
        response = self.post_json(
            "/battle-report", {"starts": [rounds[0]["start"]]}
        )

        self.assertEqual(201, response.status_code)
        report = BattleReport.objects.get(slug=response.json()["slug"])
        self.assertEqual("Battle in Amamake", report.title)
        self.assertEqual("public", report.visibility)
        self.assertEqual(1, len(report.sources["fights"]))
        self.assertEqual([AMAMAKE], report.sources["fights"][0]["systems"])
        self.assertEqual(5, self.aar().battle_summary["ships_destroyed"])
        self.assertEqual(0, self.aar().battle_summary["ships_lost"])

        self.assertIsNone(
            self.put(battle_report=False).json()["battle_report"]
        )

    def test_a_battle_report_from_the_fight_list_leaves_the_aar_alone(self):
        self.fight()
        starts = [row["at"] for row in self.draft().json()["moments"][1:]]
        first = self.post_json("/battle-report", {"starts": starts}).json()
        self.put(post=True)
        again = self.post_json("/battle-report", {"starts": starts[:1]}).json()

        self.assertNotEqual(first["slug"], again["slug"])
        self.assertEqual(first["slug"], self.aar().battle_report.slug)
        beside = self.post_json(
            "/battle-report", {"starts": starts[:1], "replace": True}
        ).json()
        self.assertEqual(beside["slug"], self.aar().battle_report.slug)

    def test_a_second_editor_never_overwrites_the_first(self):
        first = {"editor": "one", "loaded": ""}
        second = {"editor": "two", "loaded": ""}
        self.assertEqual(200, self.put(**first).status_code)
        self.assertEqual(200, self.put(prologue="More.", **first).status_code)

        response = self.put(prologue="Mine.", **second)
        self.assertEqual(400, response.status_code)
        self.assertIn("Someone else", response.json()["detail"])
        self.assertEqual("More.", self.aar().prologue)

        loaded = self.draft().json()["saved_in"]
        second = {"editor": "three", "loaded": loaded}
        self.assertEqual(200, self.put(post=True, **second).status_code)
        self.assertEqual(400, self.put(post=True, **first).status_code)

    def test_a_moment_keeps_its_fight_when_a_late_killmail_moves_it(self):
        self.fight()
        rows = self.draft().json()["moments"]
        killmail(
            300,
            self.start + timedelta(minutes=9),
            victim=4100,
            attackers=[2001],
            system=AMAMAKE,
        )
        fights.rebuild(self.fleet)
        moments = self.put(moments=rows).json()["moments"]

        self.assertEqual("3 pilots formed", moments[0]["label"])
        self.assertEqual("Amamake, 6 killed, 0 lost", moments[1]["label"])

    def test_no_fights_no_battle_report(self):
        self.fight()
        self.assertEqual(
            400, self.post_json("/battle-report", {"starts": []}).status_code
        )

    def test_screenshots_are_checked_kept_and_swept(self):
        upload = self.post_json("/images", {"size": len(JPEG)}).json()
        image = EveFleetAarImage.objects.get(pk=upload["id"])

        self.assertEqual(
            400, self.put(image_ids=[image.id]).status_code, "not uploaded"
        )
        self.bucket.objects[image.object_key] = b"<svg" + b"x" * 96
        self.assertEqual(
            400, self.put(image_ids=[image.id]).status_code, "not a JPEG"
        )
        self.bucket.objects[image.object_key] = JPEG
        body = self.put(image_ids=[image.id]).json()
        self.assertEqual([image.id], [row["id"] for row in body["images"]])

        sweep_orphan_files()
        self.assertIn(image.object_key, self.bucket.objects)
        self.assertEqual([], self.put().json()["images"])
        sweep_orphan_files()
        self.assertNotIn(image.object_key, self.bucket.objects)

    def test_a_screenshot_too_large_is_refused(self):
        response = self.post_json("/images", {"size": 6 * 1024 * 1024})
        self.assertEqual(400, response.status_code)


class AarDiscordTestCase(AarTestCase):
    def test_the_bot_posts_it_and_names_people(self):
        self.fight()
        self.post_json(
            "/battle-report",
            {
                "starts": [
                    row["at"] for row in self.draft().json()["moments"][1:]
                ]
            },
        )
        rows = self.draft().json()["moments"]
        rows[1]["text"] = "@Ann Lee had the bubble up. @everyone"
        self.put(
            moments=rows,
            went_well=["@Ann held", "@Rurik"],
            next_time=["More Devoters"],
            closing="Good fights.",
            post=True,
        )

        self.assertEqual(["thread"], self.discord.kinds())
        payload = self.discord.calls[0][1]
        self.assertEqual(
            "FC: <@9001>\n\n"
            "### Prologue\nWhy.\n\n"
            "### Battle report\n"
            "- **23:30** 3 pilots formed\n"
            "- **23:40** <@9002> had the bubble up. @everyone\n"
            "- **00:15** Amamake, 0 killed, 4 lost\n\n"
            "### Learnings\n"
            "**Went well**\n- @Ann held\n- @Rurik\n"
            "**Next time**\n- More Devoters\n\n"
            "### Closing\nGood fights.",
            payload["content"],
        )
        self.assertEqual(
            {"parse": [], "users": ["9001", "9002"]},
            payload["allowed_mentions"],
        )
        embed = payload["embeds"][0]
        self.assertEqual("Battle in Amamake", embed["title"])
        self.assertIn("/brs/", embed["url"])
        self.assertIn("5 ships\nLost", embed["description"])
        self.assertEqual(
            f"https://my.minmatar.org/fleets/history/{self.fleet.id}",
            payload["components"][0]["components"][0]["url"],
        )
        self.fleet.refresh_from_db()
        self.assertEqual(
            f"https://discord.com/channels/1041/{THREAD}", self.fleet.aar_link
        )
        body = self.client.get(self.url(), **self.auth()).json()
        self.assertEqual("posted", body["discord"])
        self.assertEqual(["Ann Lee", "Ann", "Rurik"], body["mentions"])
        self.assertEqual([], body["pilots"])

    def test_an_edit_changes_the_same_post(self):
        self.put(post=True)
        self.put(prologue="Better.", title="2026-12-22 New", post=True)

        self.assertEqual(["thread", "reopen", "edit"], self.discord.kinds())
        self.assertEqual("2026-12-22 New", self.discord.calls[1][1])
        self.assertIn("Better.", self.discord.calls[2][1]["content"])
        self.assertEqual(THREAD, self.discord.calls[2][3])

    def test_a_long_report_continues_and_shrinks(self):
        upload = self.post_json("/images", {"size": len(JPEG)}).json()
        key = EveFleetAarImage.objects.get(pk=upload["id"]).object_key
        self.bucket.objects[key] = JPEG
        text = "\n\n".join(["Word " * 100] * 10)
        self.put(prologue=text, image_ids=[upload["id"]], post=True)

        kinds = self.discord.kinds()
        self.assertEqual("thread", kinds[0])
        self.assertEqual({"message"}, set(kinds[1:]))
        for call in self.discord.calls:
            self.assertLessEqual(len(call[1]["content"]), 2000)
        # The screenshots and the button go under the whole report.
        self.assertEqual([], self.discord.calls[0][1]["components"])
        self.assertEqual([], self.discord.calls[0][2])
        self.assertEqual(["screenshot-1.jpg"], self.discord.calls[-1][2])
        made = len(kinds)
        self.assertEqual(made, len(self.aar().message_ids))

        self.discord.calls.clear()
        self.put(prologue="Short.", post=True)
        self.assertEqual(
            ["reopen", "edit"] + ["delete"] * (made - 1), self.discord.kinds()
        )
        self.assertEqual([THREAD], self.aar().message_ids)

    def test_fleets_the_alliance_cannot_see_stay_on_the_site(self):
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        body = self.put(post=True).json()

        self.assertEqual("private", body["site_only"])
        self.assertEqual("", body["discord"])
        self.assertIsNotNone(body["posted_at"])
        self.assertEqual([], self.discord.calls)

        # Opened to the alliance: it waits for someone to save it.
        EveFleet.objects.filter(pk=self.fleet.pk).update(
            declassified_at=timezone.now()
        )
        self.assertEqual("site", self.draft().json()["discord"])
        self.put(post=True)
        self.assertEqual(["thread"], self.discord.kinds())

    def test_a_post_that_may_exist_is_never_repeated(self):
        self.discord.fail["thread"] = [requests.ReadTimeout()]
        self.put(post=True)

        self.assertEqual("failed", self.aar().discord_state)
        aar_post.sync(self.aar().pk)
        self.assertEqual(["thread"], self.discord.kinds())
        # The FC looks, and saves again.
        self.put(post=True)
        self.assertEqual(["thread", "thread"], self.discord.kinds())
        self.assertEqual("", self.aar().discord_state)

    def test_a_refused_post_is_retried_later(self):
        self.put()
        self.aar()
        EveFleetAar.objects.update(posted_at=timezone.now())
        self.discord.fail["thread"] = [refused(503)]
        with self.assertRaises(aar_post.TryLater):
            aar_post.sync(self.aar().pk)

        self.assertEqual("", self.aar().discord_state)
        self.assertIsNone(self.aar().sending_at)
        aar_post.sync(self.aar().pk)
        self.assertEqual(THREAD, self.aar().thread_id)

    def test_a_deleted_thread_stays_deleted(self):
        self.put(post=True)
        self.discord.fail["edit"] = [refused(404)]
        self.put(prologue="Again.", post=True)
        self.put(prologue="And again.", post=True)

        self.assertEqual(["thread", "reopen", "edit"], self.discord.kinds())
        self.assertEqual("gone", self.aar().discord_state)
        self.fleet.refresh_from_db()
        self.assertIsNone(self.fleet.aar_link)

    def test_a_deleted_continuation_is_sent_again(self):
        text = "\n\n".join(["Word " * 100] * 10)
        self.put(prologue=text, post=True)
        before = self.aar().message_ids
        self.assertEqual(4, len(before))
        self.discord.calls.clear()

        real = self.discord.replace_message

        def missing(channel_id, message_id, payload, files=()):
            if message_id == before[1]:
                raise refused(404)
            real(channel_id, message_id, payload, files)

        self.discord.replace_message = missing
        self.discord.fail["delete"] = [refused(503)]
        with self.assertRaises(aar_post.TryLater):
            aar_post.sync(self.aar().pk)
        self.discord.fail["delete"] = [refused(404)]
        aar_post.sync(self.aar().pk)

        aar = self.aar()
        self.assertEqual("", aar.discord_state)
        self.assertEqual(4, len(aar.message_ids))
        self.assertEqual(before[0], aar.message_ids[0])
        self.assertNotIn(before[1], aar.message_ids)

    def test_a_save_during_a_send_is_sent_too(self):
        self.put(post=True)
        self.discord.calls.clear()
        EveFleetAar.objects.update(prologue="First.")
        real = self.discord.replace_message

        def busy(*args):
            real(*args)
            if len(self.discord.calls) == 2:
                EveFleetAar.objects.update(prologue="Second.")

        self.discord.replace_message = busy
        aar_post.sync(self.aar().pk)

        self.assertIn("Second.", self.discord.calls[-1][1]["content"])
        self.assertIsNone(self.aar().sending_at)

    def test_a_pilot_without_discord_is_not_someone_else(self):
        ann = User.objects.create_user("ann")
        DiscordUser.objects.create(id=9003, discord_tag="ann", user=ann)
        EveCharacter.objects.create(
            character_id=2001, character_name="Ann", user=ann
        )
        EveCharacter.objects.filter(character_id=2002).update(user=None)
        self.put(prologue="@Ann and @Ann Lee", post=True)

        self.assertIn(
            "<@9003> and @Ann Lee", self.discord.calls[0][1]["content"]
        )

    def test_screenshots_past_one_messages_room_stay_on_the_site(self):
        aar = EveFleetAar.objects.create(eve_fleet=self.fleet)
        for position in range(6):
            EveFleetAarImage.objects.create(
                aar=aar,
                object_key=f"k{position}",
                size_bytes=5 * 1024 * 1024,
                attached=True,
                position=position,
            )
        self.assertEqual(
            ["k0", "k1", "k2", "k3"], aar_post.render(aar)["images"]
        )

    def test_a_post_nobody_sent_says_so(self):
        self.put(post=True)
        EveFleetAar.objects.update(
            thread_id=None, updated_at=timezone.now() - timedelta(hours=2)
        )
        self.assertEqual("failed", self.draft().json()["discord"])

    def test_one_sender_at_a_time(self):
        self.put(post=True)
        self.discord.calls.clear()
        EveFleetAar.objects.update(
            sending_at=timezone.now(), prologue="Changed"
        )
        aar_post.sync(self.aar().pk)
        self.assertEqual([], self.discord.calls)

        EveFleetAar.objects.update(
            sending_at=timezone.now() - timedelta(minutes=10)
        )
        aar_post.sync(self.aar().pk)
        self.assertEqual(["reopen", "edit"], self.discord.kinds())

    def test_a_sender_that_died_starting_the_thread(self):
        self.put()
        EveFleetAar.objects.update(
            posted_at=timezone.now(),
            sending_at=timezone.now() - timedelta(minutes=10),
        )
        aar_post.sync(self.aar().pk)

        self.assertEqual([], self.discord.calls)
        self.assertEqual("failed", self.aar().discord_state)


class SplitTextTestCase(SimpleTestCase):
    def test_breaks_between_paragraphs_then_lines_then_words(self):
        self.assertEqual(
            ["aaaa", "bbbb"], aar_post.split_text("aaaa\n\nbbbb", 8)
        )
        self.assertEqual(
            ["aaaa", "bbbb"], aar_post.split_text("aaaa\nbbbb", 8)
        )
        self.assertEqual(["aaaa", "bbbb"], aar_post.split_text("aaaa bbbb", 8))
        self.assertEqual(["aaaaaaaa", "aa"], aar_post.split_text("a" * 10, 8))
        self.assertEqual(["short"], aar_post.split_text("short", 8))

"""The footage library: big uploads in parts, and who may send them."""

import http.server
import importlib.util
import io
import json
import shutil
import tempfile
import threading
import urllib.error
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from agent_access import media_tools
from agent_access.keys import create_key
from agent_access.models import AgentKey, AgentMediaSettings
from publishing import footage
from publishing.models import Footage, FootageStatus

API = "/api/publishing/footage/upload"
SCRIPT = Path(__file__).resolve().parents[3] / "scripts/footage_upload.py"


def load_uploader():
    spec = importlib.util.spec_from_file_location("footage_upload", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FootageTestCase(TestCase):
    def setUp(self):
        self.bucket = footage.FakeFootageStorage()
        stack = ExitStack()
        stack.enter_context(footage.use_storage(self.bucket))
        self.addCleanup(stack.close)
        parts = mock.patch.object(footage, "PART_BYTES", 10)
        parts.start()
        self.addCleanup(parts.stop)
        self.key, _ = create_key("pc", can_review_media=True)

    def start(self, *files, **details):
        return footage.start_upload(
            [{"name": n, "size": s} for n, s in files],
            user=None,
            agent_key=self.key,
            details=details,
        )

    def post(self, code, path, body):
        return self.client.post(
            f"{API}{path}",
            json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {code}",
        )

    def put(self, url, data):
        query = parse_qs(urlparse(url).query)
        self.assertEqual(int(query["size"][0]), len(data))
        self.bucket.uploads[query["upload"][0]][int(query["part"][0])] = data

    def send_all(self, code, row, data):
        plan = self.post(code, f"/{row.pk}/links", {}).json()
        for part in plan["send"]:
            start = (part["number"] - 1) * 10
            self.put(part["url"], data[start : start + part["size"]])

    def md5s(self, data):
        return [footage.md5(data[i : i + 10]) for i in range(0, len(data), 10)]


class UploadTests(FootageTestCase):
    DATA = b"0123456789abcdefghijXYZ"

    def test_a_file_in_parts_is_stored_whole(self):
        code, (row,) = self.start(("fight.mkv", 23))
        self.send_all(code, row, self.DATA)
        reply = self.post(
            code, f"/{row.pk}/finish", {"md5s": self.md5s(self.DATA)}
        ).json()
        self.assertEqual(reply, {"status": "ready", "redo": []})
        row.refresh_from_db()
        self.assertEqual(row.status, FootageStatus.READY)
        self.assertEqual(self.bucket.objects[row.object_key], self.DATA)

    def test_a_stopped_upload_asks_only_for_what_is_missing(self):
        code, (row,) = self.start(("fight.mp4", 23))
        plan = self.post(code, f"/{row.pk}/links", {}).json()
        self.put(plan["send"][1]["url"], self.DATA[10:20])
        # A new code for the same file carries on with the same upload.
        code, (again,) = self.start(("fight.mp4", 23))
        self.assertEqual(again.pk, row.pk)
        plan = self.post(code, f"/{row.pk}/links", {}).json()
        self.assertEqual([p["number"] for p in plan["send"]], [1, 3])
        self.assertEqual(
            plan["held"], [{"number": 2, "md5": footage.md5(b"abcdefghij")}]
        )

    def test_a_damaged_part_is_sent_again_and_never_joined(self):
        code, (row,) = self.start(("fight.mp4", 23))
        self.send_all(code, row, b"0123456789abcdefghiJXYZ")
        reply = self.post(
            code, f"/{row.pk}/finish", {"md5s": self.md5s(self.DATA)}
        ).json()
        self.assertEqual(reply, {"status": "uploading", "redo": [2]})
        self.assertEqual(self.bucket.objects, {})
        plan = self.post(code, f"/{row.pk}/links", {"redo": [2]}).json()
        self.assertEqual([p["number"] for p in plan["send"]], [2])

    def test_finishing_with_parts_missing_names_them(self):
        code, (row,) = self.start(("fight.mp4", 23))
        self.post(code, f"/{row.pk}/links", {})
        reply = self.post(
            code, f"/{row.pk}/finish", {"md5s": self.md5s(self.DATA)}
        ).json()
        self.assertEqual(reply["redo"], [1, 2, 3])

    def test_the_wrong_number_of_checksums_is_refused(self):
        code, (row,) = self.start(("fight.mp4", 23))
        reply = self.post(code, f"/{row.pk}/finish", {"md5s": ["x"]})
        self.assertEqual(reply.status_code, 400)

    def test_an_expired_upload_starts_over(self):
        code, (row,) = self.start(("fight.mp4", 23))
        self.post(code, f"/{row.pk}/links", {})
        self.bucket.uploads.clear()
        plan = self.post(code, f"/{row.pk}/links", {}).json()
        self.assertEqual(len(plan["send"]), 3)

    def test_a_finish_whose_answer_was_lost_is_settled(self):
        code, (row,) = self.start(("fight.mp4", 23))
        self.post(code, f"/{row.pk}/links", {})
        self.bucket.uploads.clear()
        self.bucket.objects[row.object_key] = self.DATA
        reply = self.post(code, f"/{row.pk}/links", {}).json()
        self.assertEqual(reply["status"], "ready")

    def store(self, name="fight.mp4", data=DATA):
        code, (row,) = self.start((name, len(data)))
        self.send_all(code, row, data)
        self.post(code, f"/{row.pk}/finish", {"md5s": self.md5s(data)})
        return row

    def test_a_stored_file_is_not_sent_twice(self):
        row = self.store()
        code, (again,) = self.start(("fight.mp4", 23))
        self.assertEqual(again.pk, row.pk)
        plan = self.post(code, f"/{row.pk}/links", {}).json()
        self.assertEqual((plan["status"], plan["send"]), ("ready", []))
        self.assertEqual(
            [p["md5"] for p in plan["held"]], self.md5s(self.DATA)
        )

    def test_a_file_deleted_from_storage_is_sent_again(self):
        row = self.store()
        self.bucket.objects.clear()
        code, _ = self.start(("fight.mp4", 23))
        plan = self.post(code, f"/{row.pk}/links", {}).json()
        self.assertEqual((plan["status"], len(plan["send"])), ("uploading", 3))
        row.refresh_from_db()
        self.assertEqual(row.status, FootageStatus.UPLOADING)

    def test_names_that_differ_only_in_case_are_two_files(self):
        _, rows = self.start(("a.mp4", 23), ("A.mp4", 23))
        self.assertNotEqual(rows[0].pk, rows[1].pk)

    def test_many_parts_come_a_page_at_a_time(self):
        code, (row,) = self.start(("long.mov", 1000))
        plan = self.post(code, f"/{row.pk}/links", {}).json()
        self.assertEqual(len(plan["send"]), footage.LINKS_AT_ONCE)

    def test_new_details_never_replace_what_someone_wrote(self):
        self.start(("fight.mp4", 23), recorded_by="Tia")
        _, (row,) = self.start(
            ("fight.mp4", 23), recorded_by="Wrong", solar_system="Amamake"
        )
        self.assertEqual(
            (row.recorded_by, row.solar_system), ("Tia", "Amamake")
        )

    def test_files_it_does_not_keep_are_refused(self):
        for files in (
            [],
            [("notes.txt", 5)],
            [("noextension", 5)],
            [("a.mp4", 0)],
            [("a.mp4", footage.MAX_BYTES + 1)],
            [("a.mp4", True)],
            [("a.mp4", 5), ("a.mp4", 5)],
        ):
            with self.subTest(files=files):
                with self.assertRaises(footage.FootageError):
                    self.start(*files)


class UploadCodeTests(FootageTestCase):
    def status(self, code):
        return self.client.get(
            API, HTTP_AUTHORIZATION=f"Bearer {code}"
        ).status_code

    def test_a_code_opens_only_its_own_files(self):
        code, _ = self.start(("a.mp4", 5))
        _, (other,) = self.start(("b.mp4", 5))
        names = [
            f["name"]
            for f in self.client.get(
                API, HTTP_AUTHORIZATION=f"Bearer {code}"
            ).json()["files"]
        ]
        self.assertEqual(names, ["a.mp4"])
        reply = self.post(code, f"/{other.pk}/links", {})
        self.assertEqual(reply.status_code, 404)

    def test_no_code_or_a_made_up_one_is_refused(self):
        self.assertEqual(self.client.get(API).status_code, 401)
        self.assertEqual(self.status("made-up"), 401)

    def test_a_code_lasts_a_week(self):
        code, _ = self.start(("a.mp4", 5))
        now = timezone.now().timestamp()
        for days, expected in ((6.9, 200), (7.1, 401)):
            later = now + timedelta(days=days).total_seconds()
            with mock.patch(
                "django.core.signing.time.time", return_value=later
            ):
                self.assertEqual(self.status(code), expected)

    def test_a_code_stops_with_its_key_or_the_switches(self):
        code, _ = self.start(("a.mp4", 5))
        self.assertEqual(self.status(code), 200)
        AgentMediaSettings.objects.update_or_create(
            pk=1, defaults={"writes_enabled": False}
        )
        self.assertEqual(self.status(code), 401)
        AgentMediaSettings.objects.update(writes_enabled=True)
        AgentKey.objects.update(revoked_at=timezone.now())
        self.assertEqual(self.status(code), 401)

    def test_a_code_stops_when_its_pilot_is_no_longer_an_admin(self):
        boss = User.objects.create_superuser("boss")
        code, _ = footage.start_upload(
            [{"name": "a.mp4", "size": 5}],
            user=boss,
            agent_key=self.key,
            details={},
        )
        self.assertEqual(self.status(code), 200)
        User.objects.filter(pk=boss.pk).update(is_superuser=False)
        self.assertEqual(self.status(code), 401)


class FootageToolTests(FootageTestCase):
    def call(self, name, **arguments):
        tool = next(t for t in media_tools.TOOLS if t.name == name)
        return media_tools.run(tool, arguments, self.key, {})

    def test_the_connector_gives_a_code_and_the_uploader(self):
        output, error = self.call(
            "start_footage_upload",
            files=[{"name": "a.mkv", "size": 5, "recorded_on": "2026-12-01"}],
            recorded_by="Tia",
        )
        self.assertEqual(error, "")
        self.assertIsNotNone(footage.batch_of(output["upload_code"]))
        self.assertEqual(output["files"][0]["recorded_on"], "2026-12-01")
        self.assertTrue(output["files"][0]["needs_details"])

    def test_a_bad_date_is_refused(self):
        _, error = self.call(
            "start_footage_upload",
            files=[{"name": "a.mkv", "size": 5}],
            recorded_on="yesterday",
        )
        self.assertIn("YYYY-MM-DD", error)

    def test_only_a_stored_file_has_a_link(self):
        _, (row,) = self.start(("a.mp4", 5))
        output, _ = self.call("find_footage", footage_id=row.pk)
        self.assertNotIn("link", output["footage"][0])
        Footage.objects.update(status=FootageStatus.READY)
        _, error = self.call("find_footage", footage_id=row.pk)
        self.assertIn("deleted", error)
        self.bucket.objects[row.object_key] = b"12345"
        output, _ = self.call("find_footage", footage_id=row.pk)
        self.assertIn(row.object_key, output["footage"][0]["link"])

    def test_search_matches_every_word_across_the_details(self):
        self.start(("a.mp4", 5), solar_system="Amamake", tags=["dreads"])
        self.start(("b.mp4", 5), solar_system="Amamake")
        output, _ = self.call("find_footage", query="amamake Dreads")
        self.assertEqual(
            [f["file_name"] for f in output["footage"]], ["a.mp4"]
        )

    def test_describing_fills_in_the_details(self):
        _, (row,) = self.start(("a.mp4", 5))
        output, error = self.call(
            "describe_footage",
            footage_id=row.pk,
            recorded_by="Tia",
            description="Dread brawl",
            shows_interface=False,
        )
        self.assertEqual(error, "")
        self.assertFalse(output["needs_details"])
        output, _ = self.call("find_footage", needs_details=True)
        self.assertEqual(output["count"], 0)

    def test_writes_switched_off_refuse_uploads_and_details(self):
        _, (row,) = self.start(("a.mp4", 5))
        AgentMediaSettings.objects.update_or_create(
            pk=1, defaults={"writes_enabled": False}
        )
        for name, args in (
            (
                "start_footage_upload",
                {"files": [{"name": "b.mp4", "size": 1}]},
            ),
            ("describe_footage", {"footage_id": row.pk, "description": "x"}),
        ):
            _, error = self.call(name, **args)
            self.assertIn("switched off", error)


class UploaderScriptTests(FootageTestCase):
    """The script people run, against the real endpoints."""

    DATA = b"0123456789abcdefghijXYZ"

    def setUp(self):
        super().setUp()
        self.uploader = load_uploader()
        self.fail_puts = 0
        self.puts = []
        self.said = []
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        (self.folder / "Dec").mkdir()
        (self.folder / "Dec" / "fight.MKV").write_bytes(self.DATA)
        (self.folder / "notes.txt").write_text("not a video")
        for target, fake in (
            ("send", self.send),
            ("print", self.said.append),
        ):
            patch = mock.patch.object(self.uploader, target, fake, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        sleep = mock.patch.object(self.uploader.time, "sleep")
        sleep.start()
        self.addCleanup(sleep.stop)
        # Threads would each open their own test database connection.
        mock_one = mock.patch.object(self.uploader, "AT_ONCE", 1)
        mock_one.start()
        self.addCleanup(mock_one.stop)

    def send(self, request, timeout):  # pylint: disable=unused-argument
        url = request.full_url
        if url.startswith("https://b2.test"):
            if self.fail_puts:
                self.fail_puts -= 1
                raise urllib.error.URLError("connection reset")
            self.puts.append(url)
            self.put(url, b"".join(request.data))
            return b"", {}
        path = urlparse(url).path
        kwargs = {"HTTP_AUTHORIZATION": request.get_header("Authorization")}
        reply = (
            self.client.get(path, **kwargs)
            if request.data is None
            else self.client.post(
                path, request.data, content_type="application/json", **kwargs
            )
        )
        if reply.status_code >= 400:
            raise urllib.error.HTTPError(
                url, reply.status_code, "", {}, io.BytesIO(reply.content)
            )
        return reply.content, {}

    def begin(self):
        code, rows = footage.start_upload(
            self.uploader.videos(self.folder),
            user=None,
            agent_key=self.key,
            details={},
        )
        return code, rows

    def run_it(self, code):
        return self.uploader.run(self.uploader.API, code, self.folder)

    def test_it_lists_only_videos(self):
        (item,) = self.uploader.videos(self.folder)
        self.assertEqual((item["name"], item["size"]), ("Dec/fight.MKV", 23))

    def test_it_sends_a_folder_through_dropped_connections(self):
        code, (row,) = self.begin()
        self.fail_puts = 4
        self.assertEqual(self.run_it(code), 0, self.said)
        self.assertEqual(self.bucket.objects[row.object_key], self.DATA)
        self.assertEqual(len(self.puts), 3)
        # Again: nothing is sent.
        self.assertEqual(self.run_it(code), 0, self.said)
        self.assertEqual(len(self.puts), 3)

    def test_it_replaces_a_part_that_differs_from_the_file(self):
        code, (row,) = self.begin()
        plan = footage.links(row.pk, row.batch, [])
        self.put(plan["send"][0]["url"], b"xxxxxxxxxx")
        self.assertEqual(self.run_it(code), 0, self.said)
        self.assertEqual(self.bucket.objects[row.object_key], self.DATA)

    def test_it_gives_up_and_says_so_when_storage_keeps_refusing(self):
        code, _ = self.begin()
        self.fail_puts = 10_000
        self.assertEqual(self.run_it(code), 1)
        self.assertEqual(self.bucket.objects, {})

    def test_a_different_file_with_a_stored_name_and_size_is_not_skipped(self):
        code, _ = self.begin()
        self.assertEqual(self.run_it(code), 0, self.said)
        (self.folder / "Dec" / "fight.MKV").write_bytes(self.DATA[::-1])
        code, _ = self.begin()
        self.assertEqual(self.run_it(code), 1)
        self.assertTrue(any("different file" in s for s in self.said))

    def test_it_stops_when_stored_parts_never_match(self):
        code, _ = self.begin()
        with mock.patch.object(footage, "md5", lambda data: "never"):
            self.assertEqual(self.run_it(code), 1)
        self.assertLess(len(self.puts), 30)
        self.assertEqual(self.bucket.objects, {})

    def test_it_names_the_videos_the_code_does_not_cover(self):
        code, _ = self.begin()
        (self.folder / "later.mp4").write_bytes(b"new")
        (self.folder / "old.avi").write_bytes(b"old")
        # No extension, but it begins like an MKV, and like an MP4.
        (self.folder / "titans").write_bytes(b"\x1aE\xdf\xa3 video")
        (self.folder / "dreads").write_bytes(b"\0\0\0 ftypisom")
        (self.folder / "readme").write_bytes(b"not a video")
        self.assertEqual(self.run_it(code), 4)
        said = "\n".join(self.said)
        self.assertIn("later.mp4", said)
        self.assertIn("old.avi", said)
        self.assertIn("titans", said)
        self.assertIn("dreads", said)
        self.assertNotIn("readme", said)

    def test_a_file_that_changed_is_not_sent(self):
        code, _ = self.begin()
        (self.folder / "Dec" / "fight.MKV").write_bytes(b"short")
        self.assertEqual(self.run_it(code), 1)
        self.assertEqual(self.puts, [])


class SendPartTests(SimpleTestCase):
    """One part over a real connection."""

    def setUp(self):
        self.uploader = load_uploader()
        self.got = []
        self.answers = True
        self.done = threading.Event()
        test = self

        class Storage(http.server.BaseHTTPRequestHandler):
            def do_PUT(self):  # pylint: disable=invalid-name
                size = int(self.headers["Content-Length"])
                test.got.append((dict(self.headers), self.rfile.read(size)))
                if test.answers:
                    self.send_response(200)
                    self.end_headers()
                else:
                    test.done.wait(10)

            def log_message(self, *args):  # pylint: disable=arguments-differ
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Storage)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.done.set)
        self.url = f"http://127.0.0.1:{server.server_port}/part"
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        self.file = folder / "fight.mkv"
        self.data = bytes(range(256)) * 10
        self.file.write_bytes(self.data)

    def send_it(self):
        part = {"number": 1, "size": len(self.data), "url": self.url}
        with mock.patch.object(self.uploader, "PIECE", 1000), mock.patch(
            "builtins.print"
        ):
            return self.uploader.send_part(self.file, part, len(self.data))

    def test_a_part_arrives_whole_with_its_size(self):
        self.assertTrue(self.send_it())
        self.assertEqual(len(self.got), 1)
        headers, body = self.got[0]
        self.assertEqual(body, self.data)
        # Storage refuses a part sent without its size up front.
        self.assertNotIn("Transfer-Encoding", headers)

    def test_a_stuck_part_is_given_up_to_be_sent_again(self):
        self.assertLessEqual(self.uploader.STALL, 120)
        self.answers = False
        with mock.patch.object(self.uploader, "STALL", 0.3):
            self.assertFalse(self.send_it())


class RealStorageTests(SimpleTestCase):
    """What is asked of B2, without asking it."""

    SETTINGS = {
        "FOOTAGE_B2_ENDPOINT": "https://s3.b2.test",
        "FOOTAGE_B2_REGION": "us-test-1",
        "FOOTAGE_B2_KEY_ID": "id",
        "FOOTAGE_B2_APPLICATION_KEY": "secret",
        "FOOTAGE_B2_BUCKET": "footage-bucket",
    }

    @override_settings(**SETTINGS)
    def test_part_links_are_signed_for_the_footage_bucket_and_size(self):
        url = footage.FootageStorage().presign_part("k.mp4", "up", 3, 77)
        query = parse_qs(urlparse(url).query)
        self.assertIn("footage-bucket", url)
        self.assertEqual(query["partNumber"], ["3"])
        self.assertIn("content-length", query["X-Amz-SignedHeaders"][0])

    @override_settings(**SETTINGS)
    def test_every_page_of_parts_is_read(self):
        store = footage.FootageStorage()

        def page(**kwargs):
            first = kwargs["PartNumberMarker"] == 0
            return {
                "Parts": [
                    {
                        "PartNumber": 1 if first else 2,
                        "Size": 5,
                        "ETag": '"ab"',
                    }
                ],
                "IsTruncated": first,
                "NextPartNumberMarker": 1 if first else 2,
            }

        store.client = mock.Mock(list_parts=page)
        self.assertEqual(
            store.parts("k", "up"),
            [footage.Part(1, 5, "ab"), footage.Part(2, 5, "ab")],
        )

    @override_settings(FOOTAGE_B2_KEY_ID="")
    def test_without_settings_it_says_it_is_not_set_up(self):
        with self.assertRaises(footage.FootageError) as caught:
            footage.bucket()
        self.assertEqual(caught.exception.status, 503)

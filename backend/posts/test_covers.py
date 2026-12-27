import io
from datetime import timedelta
from unittest.mock import MagicMock, patch

import requests
from celery.exceptions import SoftTimeLimitExceeded
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from PIL import Image

from app.safe_fetch import UnresolvedHost, UnsafeAddress
from posts import covers, tasks
from posts.models import EvePost

PICTURE = "https://i.redd.it/poster.png"


def png(width, height):
    body = io.BytesIO()
    Image.new("RGB", (width, height)).save(body, "PNG")
    return body.getvalue()


def reply(body=b"", status=200):
    answer = MagicMock(status_code=status)
    answer.__enter__.return_value = answer
    answer.iter_content.return_value = [
        body[i : i + 1024] for i in range(0, len(body), 1024)
    ]
    return answer


class PictureSizeTestCase(TestCase):
    def size(self, answer=None, url=PICTURE, address="1.1.1.1"):
        with patch.object(
            covers, "public_address", side_effect=[address]
        ), patch.object(
            covers.requests, "get", side_effect=[answer]
        ) as self.get:
            return covers.picture_size(url)

    def test_reads_width_and_height(self):
        self.assertEqual((640, 905), self.size(reply(png(640, 905))))

    def test_stops_reading_once_the_size_is_known(self):
        chunks = iter([png(300, 400)[:200], b"more", b"never read"])
        answer = reply()
        answer.iter_content.return_value = chunks
        self.assertEqual((300, 400), self.size(answer))
        self.assertIn(b"never read", list(chunks))

    def test_a_page_or_a_missing_picture_has_no_size(self):
        self.assertIsNone(self.size(reply(b"<html>" * 2000)))
        self.assertIsNone(self.size(reply(status=404)))
        self.assertIsNone(self.size(reply(status=302)))

    def test_a_busy_host_is_tried_later(self):
        for answer in (
            reply(status=429),
            reply(status=403),
            reply(status=503),
            requests.ConnectionError(),
        ):
            with self.assertRaises(covers.TryLater):
                self.size(answer)
        with self.assertRaises(covers.TryLater):
            self.size(address=UnresolvedHost("no such host"))

    def test_the_task_time_limit_is_not_a_bad_picture(self):
        answer = reply()
        answer.iter_content.side_effect = SoftTimeLimitExceeded()
        with self.assertRaises(SoftTimeLimitExceeded):
            self.size(answer)

    def test_an_address_inside_our_network_is_never_asked(self):
        self.assertIsNone(self.size(address=UnsafeAddress("private")))
        self.get.assert_not_called()
        self.assertIsNone(self.size(url="http://i.redd.it/poster.png"))
        self.get.assert_not_called()


class MeasurePostCoversTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="poster")
        self.days = 0

    def post(self, title, url=PICTURE, state="published"):
        self.days += 1
        return EvePost.objects.create(
            title=title,
            slug=title,
            seo_description=title,
            content=f"![image]({url})" if url else "Only words",
            state=state,
            user=self.user,
            date_posted=timezone.now() - timedelta(days=self.days),
        )

    def run_task(self, *sizes):
        with patch.object(
            tasks, "picture_size", side_effect=list(sizes)
        ) as self.read, patch.object(tasks.random, "shuffle"):
            tasks.measure_post_covers()

    def listed(self):
        rows = self.client.get("/api/blog/posts?status=published").json()
        return {
            row["title"]: (row["image_width"], row["image_height"])
            for row in rows
        }

    def test_the_size_reaches_the_post_list(self):
        self.post("poster")
        self.assertEqual({"poster": (None, None)}, self.listed())
        self.run_task((800, 1200))
        self.assertEqual({"poster": (800, 1200)}, self.listed())

    def test_each_picture_is_read_once(self):
        self.post("poster")
        self.post("gone", "https://i.redd.it/gone.png")
        self.run_task((800, 1200), None)
        self.run_task()
        self.read.assert_not_called()

    def test_a_new_picture_is_read_and_the_old_size_not_shown(self):
        post = self.post("poster")
        self.run_task((800, 1200))
        post.refresh_from_db()
        post.content = "![image](https://i.redd.it/other.png)"
        post.save()
        self.assertEqual({"poster": (None, None)}, self.listed())
        self.run_task((900, 600))
        self.assertEqual({"poster": (900, 600)}, self.listed())

    def test_a_failing_picture_is_tried_again_and_hides_no_other(self):
        self.post("first")
        self.post("second", "https://i.redd.it/second.png")
        self.run_task(covers.TryLater("500"), (3, 4))
        self.assertEqual(
            {"first": (None, None), "second": (3, 4)}, self.listed()
        )
        self.run_task((1, 2))
        self.assertEqual((1, 2), self.listed()["first"])

    def test_a_busy_host_waits_for_the_next_run(self):
        for number in range(5):
            self.post(f"post{number}", f"https://i.redd.it/{number}.png")
        self.post("video", "https://i.ytimg.com/vi/a/maxresdefault.jpg")
        busy = [covers.TryLater("429")] * tasks.FAILURES_PER_HOST
        self.run_task(*busy, (1280, 720))
        self.assertEqual((1280, 720), self.listed()["video"])
        self.assertEqual((None, None), self.listed()["post4"])

    def test_drafts_and_posts_without_a_picture_are_left_alone(self):
        self.post("draft", state="draft")
        self.post("words", url="")
        self.run_task()
        self.read.assert_not_called()

    def test_a_run_reads_a_limited_number(self):
        for i in range(3):
            self.post(f"poster {i}", f"https://i.redd.it/{i}.png")
        with patch.object(tasks, "COVERS_PER_RUN", 2):
            self.run_task((1, 1), (1, 1))
        self.assertEqual(2, self.read.call_count)

    def test_a_slow_run_stops_and_the_next_carries_on(self):
        self.post("poster")
        with patch.object(tasks, "RUN_SECONDS", 0):
            self.run_task()
        self.read.assert_not_called()
        self.run_task((1, 1))
        self.assertEqual({"poster": (1, 1)}, self.listed())

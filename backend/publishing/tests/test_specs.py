"""Gate 2: the spec check, without files (ffprobe JSON and Pillow images)."""

import io

from django.test import SimpleTestCase
from PIL import Image

from app.testing import time_limit
from publishing import specs
from publishing.tests.helpers import png_bytes, probe_json

GB = 1024**3


class VideoSpecTests(SimpleTestCase):
    def test_a_1080p60_video_fits(self):
        result = specs.check_video(probe_json(), GB)
        self.assertTrue(result.ok, result.problems)
        self.assertFalse(result.is_short)
        self.assertEqual(
            result.fit_line(), "Fits: YouTube video, 1080p60, 2:00."
        )

    def test_720p_is_refused_with_the_reason(self):
        result = specs.check_video(probe_json(width=1280, height=720), GB)
        self.assertFalse(result.ok)
        self.assertEqual(
            result.fit_line(), "Doesn't fit: 1280×720 is below 1080p."
        )

    def test_low_bitrate_is_refused(self):
        result = specs.check_video(probe_json(video_bitrate=3_000_000), GB)
        self.assertIn(
            "the video bitrate is 3.0 Mbps; this resolution needs at least 6.",
            result.problems,
        )

    def test_bitrate_threshold_is_half_youtubes_at_4k30(self):
        ok = specs.check_video(
            probe_json(
                width=3840, height=2160, fps="30/1", video_bitrate=18_000_000
            ),
            GB,
        )
        low = specs.check_video(
            probe_json(
                width=3840, height=2160, fps="30/1", video_bitrate=17_000_000
            ),
            GB,
        )
        self.assertTrue(ok.ok, ok.problems)
        self.assertFalse(low.ok)

    def test_no_audio_is_refused(self):
        result = specs.check_video(probe_json(audio=False), GB)
        self.assertIn("it has no audio.", result.problems)

    def test_a_vertical_video_over_three_minutes_is_refused(self):
        result = specs.check_video(
            probe_json(width=1080, height=1920, seconds=181), GB
        )
        self.assertFalse(result.ok)
        self.assertIn(
            "at most 3 minutes; this one is 3:01.", result.problems[0]
        )

    def test_a_vertical_video_of_three_minutes_is_a_short(self):
        result = specs.check_video(
            probe_json(width=1080, height=1920, seconds=180), GB
        )
        self.assertTrue(result.ok, result.problems)
        self.assertTrue(result.is_short)
        self.assertIn("YouTube Short", result.fit_line())

    def test_a_rotated_phone_video_counts_as_vertical(self):
        probe = probe_json(width=1920, height=1080, seconds=60)
        probe["streams"][0]["side_data_list"] = [{"rotation": -90}]
        result = specs.check_video(probe, GB)
        self.assertTrue(result.is_short)
        self.assertEqual((result.width, result.height), (1080, 1920))

    def test_over_five_gb_and_wrong_codec_are_refused(self):
        result = specs.check_video(probe_json(codec="vp9"), 6 * GB)
        self.assertIn("the file is larger than 5 GB.", result.problems)
        self.assertIn("not H.264 or HEVC", " ".join(result.problems))

    def test_frame_rate_outside_24_to_60_is_refused(self):
        result = specs.check_video(probe_json(fps="120/1"), GB)
        self.assertIn("120 fps is outside 24 to 60 fps.", result.problems)

    def test_shorter_than_ten_seconds_is_refused(self):
        result = specs.check_video(probe_json(seconds=9), GB)
        self.assertIn("it is shorter than 10 seconds.", result.problems)

    def test_long_videos_pass_with_a_note(self):
        result = specs.check_video(probe_json(seconds=20 * 60), GB)
        self.assertTrue(result.ok)
        self.assertIn("verified", result.notes[0])


class ScreenshotSpecTests(SimpleTestCase):
    def _check(self, width, height):
        data = png_bytes(width, height)
        return specs.check_image(specs.open_image(data), len(data))

    def test_a_1080p_screenshot_fits(self):
        self.assertEqual(self._check(1920, 1080).problem, "")

    def test_720p_is_refused(self):
        self.assertIn("below 1920 px", self._check(1280, 720).problem)

    def test_ultrawide_is_refused(self):
        self.assertIn("crop it first", self._check(3440, 1440).problem)

    def test_a_4_by_5_portrait_fits(self):
        self.assertEqual(self._check(1600, 2000).problem, "")

    def test_a_gif_is_refused(self):
        out = io.BytesIO()
        Image.new("RGB", (10, 10)).save(out, "GIF")
        with self.assertRaises(ValueError):
            specs.open_image(out.getvalue())

    def test_garbage_is_refused_quickly(self):
        with time_limit(5), self.assertRaises(ValueError):
            specs.open_image(b"\x89PNG\r\n\x1a\nnot really a png" * 100)

    def test_a_4k_png_renders_to_a_1440px_jpeg_under_8mb(self):
        noisy = Image.effect_noise((3840, 2160), 80).convert("RGB")
        out = io.BytesIO()
        noisy.save(out, "PNG")
        image = specs.open_image(out.getvalue())
        rendered = specs.render_for_instagram(image)
        result = Image.open(io.BytesIO(rendered))
        self.assertEqual(result.format, "JPEG")
        self.assertEqual(result.size, (1440, 810))
        self.assertLessEqual(len(rendered), 8 * 1024**2)
        self.assertNotIn("exif", result.info)

    def test_fit_line_names_a_carousel(self):
        self.assertEqual(
            specs.screenshots_fit_line(6, []),
            "Fits: Instagram carousel, 6 images.",
        )

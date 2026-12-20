"""The automatic spec check (gate 2): what a video or screenshot must be.

Pure functions over ffprobe's JSON and Pillow images, so they test without
files. The values are settings (`PUBLISHING_SPEC`); changing one needs a
restart, not a code change.
"""

from __future__ import annotations

import io
import warnings
from dataclasses import dataclass, field
from fractions import Fraction

from django.conf import settings
from PIL import Image, ImageCms, ImageOps

DEFAULT_SPEC = {
    "video_max_bytes": 5 * 1024**3,
    "video_min_seconds": 10,
    "short_max_seconds": 180,
    "long_video_seconds": 15 * 60,
    "min_fps": 23.9,
    "max_fps": 60.5,
    "audio_rates": (44100, 48000),
    # Half of YouTube's recommended upload bitrate, in Mbps, by (height, fps).
    "min_mbps": {
        (1080, 30): 4,
        (1080, 60): 6,
        (1440, 30): 8,
        (1440, 60): 12,
        (2160, 30): 18,
        (2160, 60): 27,
    },
    # TikTok clips (sent to the account's drafts).
    "clip_max_bytes": 500 * 1024**2,
    "clip_min_seconds": 3,
    "clip_max_seconds": 180,
    "clip_min_width": 720,
    # Instagram Reels (Graph API): up to 300 MB, 15 minutes, 1920 px wide,
    # 23-60 fps, AAC audio when there is any.
    "reel_max_bytes": 300 * 1024**2,
    "reel_max_seconds": 15 * 60,
    "reel_max_width": 1920,
    "image_max_bytes": 30 * 1024**2,
    "image_min_long_side": 1920,
    "image_min_ratio": 0.8,  # 4:5
    "image_max_ratio": 1.91,
    "images_max": 10,
    "render_width": 1440,
    "render_max_bytes": 8 * 1024**2,
    "image_max_pixels": 80_000_000,
}

VIDEO_TYPES = {"video/mp4": "mp4", "video/quicktime": "mov"}
IMAGE_TYPES = {"image/png": "png", "image/jpeg": "jpg"}
VIDEO_CODECS = {"h264", "hevc"}
AUDIO_CODECS = {"aac"}
CONTAINERS = {"mov", "mp4", "m4a", "3gp", "3g2", "mj2"}


def spec() -> dict:
    merged = dict(DEFAULT_SPEC)
    merged.update(getattr(settings, "PUBLISHING_SPEC", {}) or {})
    return merged


@dataclass
class VideoCheck:
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    width: int = 0
    height: int = 0
    fps: float = 0.0
    seconds: float = 0.0
    video_mbps: float = 0.0
    is_short: bool = False
    label: str = ""

    @property
    def ok(self) -> bool:
        return not self.problems

    def fit_line(self) -> str:
        if self.problems:
            return f"Doesn't fit: {self.problems[0]}"
        label = self.label or (
            "YouTube Short" if self.is_short else "YouTube video"
        )
        return (
            f"Fits: {label}, {_resolution_name(self.width, self.height)}"
            f"{round(self.fps)}, {_clock(self.seconds)}."
        )


def _clock(seconds: float) -> str:
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _resolution_name(width: int, height: int) -> str:
    short_side = min(width, height)
    if short_side >= 2160:
        return "4K"
    if short_side >= 1440:
        return "1440p"
    return f"{short_side}p"


def _rate(value) -> float:
    try:
        rate = Fraction(str(value))
    except (ValueError, ZeroDivisionError):
        return 0.0
    return float(rate) if rate > 0 else 0.0


def _rotation(stream: dict) -> int:
    rotate = (stream.get("tags") or {}).get("rotate")
    if rotate:
        try:
            return abs(int(rotate)) % 180
        except ValueError:
            return 0
    for side in stream.get("side_data_list") or []:
        if "rotation" in side:
            return abs(int(side["rotation"])) % 180
    return 0


def _min_mbps(height: int, fps: float, table: dict) -> float:
    rows = sorted(table.items())
    fps_band = 60 if fps > 31 else 30
    best = 0.0
    for (row_height, row_fps), mbps in rows:
        if row_fps == fps_band and height >= row_height:
            best = mbps
    return float(best)


def _check_shape(result: VideoCheck, width: int, height: int) -> None:
    if height > width:
        if width < 1080 or height < 1920:
            result.problems.append(
                f"{width}×{height} is below 1080×1920 for a vertical video."
            )
        elif abs(width / height - 9 / 16) > 0.02:
            result.problems.append(f"{width}×{height} isn't 9:16.")
    elif width < 1920 or height < 1080:
        result.problems.append(f"{width}×{height} is below 1080p.")
    elif abs(width / height - 16 / 9) > 0.02:
        result.problems.append(f"{width}×{height} isn't 16:9.")


def _check_length(result: VideoCheck, s: dict) -> None:
    if not s["min_fps"] <= result.fps <= s["max_fps"]:
        result.problems.append(
            f"{result.fps:.0f} fps is outside 24 to 60 fps."
        )
    if result.seconds < s["video_min_seconds"]:
        result.problems.append("it is shorter than 10 seconds.")
    if result.height > result.width:
        result.is_short = True
        if result.seconds > s["short_max_seconds"]:
            result.problems.append(
                "a vertical video is a Short, at most 3 minutes; this one "
                f"is {_clock(result.seconds)}."
            )
    elif result.seconds > s["long_video_seconds"]:
        result.notes.append(
            "Over 15 minutes: the channel must be verified to upload it."
        )


def _check_bitrate(result: VideoCheck, fmt, video, audio, s: dict) -> None:
    bitrate = int(video.get("bit_rate") or 0)
    if not bitrate:
        total = int(fmt.get("bit_rate") or 0)
        audio_rate = int((audio or {}).get("bit_rate") or 0)
        bitrate = max(total - audio_rate, 0)
    result.video_mbps = bitrate / 1_000_000
    needed = _min_mbps(
        min(result.width, result.height), result.fps, s["min_mbps"]
    )
    if bitrate and needed and result.video_mbps < needed:
        result.problems.append(
            f"the video bitrate is {result.video_mbps:.1f} Mbps; this "
            f"resolution needs at least {needed:g}."
        )


def _check_audio(result: VideoCheck, audio, s: dict) -> None:
    if audio is None:
        result.problems.append("it has no audio.")
        return
    if audio.get("codec_name") not in AUDIO_CODECS:
        result.problems.append(
            f"the audio is {audio.get('codec_name')}, not AAC."
        )
    if int(audio.get("channels") or 0) != 2:
        result.problems.append("the audio isn't stereo.")
    if int(audio.get("sample_rate") or 0) not in s["audio_rates"]:
        result.problems.append("the audio isn't 44.1 or 48 kHz.")


def check_video(probe: dict, size_bytes: int) -> VideoCheck:
    """Gate 2 for a video, from `ffprobe -show_format -show_streams`."""
    s = spec()
    result = VideoCheck()
    fmt = probe.get("format") or {}
    streams = probe.get("streams") or []
    video = next((x for x in streams if x.get("codec_type") == "video"), None)
    audio = next((x for x in streams if x.get("codec_type") == "audio"), None)

    if size_bytes > s["video_max_bytes"]:
        result.problems.append("the file is larger than 5 GB.")
    containers = set((fmt.get("format_name") or "").split(","))
    if not containers & CONTAINERS:
        result.problems.append("it isn't an MP4 or MOV file.")
    if video is None:
        result.problems.append("it has no video stream.")
        return result

    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    if _rotation(video) == 90:
        width, height = height, width
    result.width, result.height = width, height
    result.fps = _rate(video.get("avg_frame_rate")) or _rate(
        video.get("r_frame_rate")
    )
    result.seconds = float(fmt.get("duration") or video.get("duration") or 0)
    if video.get("codec_name") not in VIDEO_CODECS:
        result.problems.append(
            f"the video is {video.get('codec_name') or 'an unknown codec'}, "
            "not H.264 or HEVC."
        )
    _check_shape(result, width, height)
    _check_length(result, s)
    _check_bitrate(result, fmt, video, audio, s)
    _check_audio(result, audio, s)
    return result


def check_reel(probe: dict, size_bytes: int) -> VideoCheck:
    """Gate 2 for an Instagram Reel: what a TikTok clip needs, within
    Instagram's limits (300 MB, 1920 px wide, AAC audio if any)."""
    s = spec()
    result = check_clip(probe, size_bytes, label="Instagram Reel")
    result.problems = [
        p
        for p in result.problems
        if "500 MB" not in p and "3 minutes" not in p
    ]
    if size_bytes > s["reel_max_bytes"]:
        result.problems.append("the file is larger than 300 MB.")
    if result.seconds > s["reel_max_seconds"]:
        result.problems.append(
            f"a Reel is at most 15 minutes; this one is {_clock(result.seconds)}."
        )
    if result.width > s["reel_max_width"]:
        result.problems.append(
            f"{result.width}×{result.height} is wider than 1920 px."
        )
    audio = next(
        (
            x
            for x in probe.get("streams") or []
            if x.get("codec_type") == "audio"
        ),
        None,
    )
    if audio is not None and audio.get("codec_name") != "aac":
        result.problems.append(
            f"the audio is {audio.get('codec_name') or 'an unknown codec'}, "
            "not AAC."
        )
    return result


def check_clip(
    probe: dict, size_bytes: int, label: str = "TikTok clip"
) -> VideoCheck:
    """Gate 2 for a TikTok clip: vertical 9:16, 3 seconds to 3 minutes.
    TikTok takes any audio (or none), so only the picture is checked."""
    s = spec()
    result = VideoCheck(label=label, is_short=True)
    fmt = probe.get("format") or {}
    streams = probe.get("streams") or []
    video = next((x for x in streams if x.get("codec_type") == "video"), None)
    if size_bytes > s["clip_max_bytes"]:
        result.problems.append("the file is larger than 500 MB.")
    containers = set((fmt.get("format_name") or "").split(","))
    if not containers & CONTAINERS:
        result.problems.append("it isn't an MP4 or MOV file.")
    if video is None:
        result.problems.append("it has no video stream.")
        return result
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    if _rotation(video) == 90:
        width, height = height, width
    result.width, result.height = width, height
    result.fps = _rate(video.get("avg_frame_rate")) or _rate(
        video.get("r_frame_rate")
    )
    result.seconds = float(fmt.get("duration") or video.get("duration") or 0)
    if video.get("codec_name") not in VIDEO_CODECS:
        result.problems.append(
            f"the video is {video.get('codec_name') or 'an unknown codec'}, "
            "not H.264 or HEVC."
        )
    if height <= width:
        result.problems.append(
            f"{width}×{height} isn't vertical; a clip is 9:16."
        )
    elif abs(width / height - 9 / 16) > 0.02:
        result.problems.append(f"{width}×{height} isn't 9:16.")
    elif width < s["clip_min_width"]:
        result.problems.append(f"{width}×{height} is below 720×1280.")
    if not s["min_fps"] <= result.fps <= s["max_fps"]:
        result.problems.append(
            f"{result.fps:.0f} fps is outside 24 to 60 fps."
        )
    if result.seconds < s["clip_min_seconds"]:
        result.problems.append("it is shorter than 3 seconds.")
    elif result.seconds > s["clip_max_seconds"]:
        result.problems.append(
            f"a clip is at most 3 minutes; this one is {_clock(result.seconds)}."
        )
    return result


@dataclass
class ImageCheck:
    problem: str = ""
    width: int = 0
    height: int = 0


def open_image(data: bytes) -> Image.Image:
    """Open an image with a pixel limit, so a huge or malformed file can't
    exhaust memory. Raises ValueError for anything that isn't PNG or JPEG."""
    previous = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = spec()["image_max_pixels"]
    try:
        with warnings.catch_warnings():
            # Pillow only warns between 1x and 2x the limit; refuse those too.
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data))
        if image.format not in ("PNG", "JPEG"):
            raise ValueError("it isn't a PNG or JPEG.")
        image.load()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise ValueError("the image has too many pixels.") from e
    except (OSError, SyntaxError) as e:
        raise ValueError("it isn't a readable PNG or JPEG.") from e
    finally:
        Image.MAX_IMAGE_PIXELS = previous
    return image


def check_image(image: Image.Image, size_bytes: int) -> ImageCheck:
    s = spec()
    width, height = image.size
    result = ImageCheck(width=width, height=height)
    if size_bytes > s["image_max_bytes"]:
        result.problem = "it is larger than 30 MB."
    elif max(width, height) < s["image_min_long_side"]:
        result.problem = f"{width}×{height} is below 1920 px on the long side."
    elif not s["image_min_ratio"] <= width / height <= s["image_max_ratio"]:
        result.problem = (
            f"{width}×{height} is outside Instagram's shapes (4:5 to 1.91:1); "
            "crop it first."
        )
    return result


def render_for_instagram(image: Image.Image) -> bytes:
    """1440 px wide, sRGB JPEG under 8 MB, no metadata. Never crops."""
    s = spec()
    image = ImageOps.exif_transpose(image)
    profile = image.info.get("icc_profile")
    if profile:
        try:
            image = ImageCms.profileToProfile(
                image,
                ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                ImageCms.createProfile("sRGB"),
                outputMode="RGB",
            )
        except (ImageCms.PyCMSError, OSError):
            pass
    image = image.convert("RGB")
    width, height = image.size
    target = s["render_width"]
    if width != target:
        image = image.resize(
            (target, max(1, round(height * target / width))),
            Image.Resampling.LANCZOS,
        )
    for quality in (92, 88, 84, 80, 75, 70, 60):
        out = io.BytesIO()
        image.save(out, "JPEG", quality=quality, optimize=True)
        if out.tell() <= s["render_max_bytes"]:
            return out.getvalue()
    raise ValueError("the rendered JPEG stays above 8 MB.")


def screenshots_fit_line(count: int, problems: list[str]) -> str:
    if problems:
        return f"Doesn't fit: {problems[0]}"
    if count == 1:
        return "Fits: Instagram post, 1 image."
    return f"Fits: Instagram carousel, {count} images."

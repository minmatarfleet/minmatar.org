"""ffprobe and ffmpeg over a short-lived signed URL: nothing is downloaded.

Only the media worker's image has ffmpeg (docker-compose-prod.yml,
`celery-media`). Every call has a subprocess timeout as well as the task's
soft time limit.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess

from PIL import Image

PROBE_SECONDS = 60
FRAME_SECONDS = 30
SHEET_COLUMNS = 4
SHEET_ROWS = 3
FRAME_WIDTH = 480


class ProbeError(Exception):
    pass


def ffmpeg_version() -> str:
    """The installed ffmpeg's version line, or "" when there is none."""
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return ""
    try:
        out = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.splitlines()[0] if out else ""


# Uploads are MP4 or MOV: read them as that and nothing else (a playlist or
# manifest in an "mp4" is not opened), over the network protocols only.
INPUT_OPTIONS = [
    "-protocol_whitelist",
    "https,http,tcp,tls,crypto",
    "-f",
    "mov",
]


def probe(url: str) -> dict:
    try:
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                *INPUT_OPTIONS,
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                url,
            ],
            capture_output=True,
            text=True,
            timeout=PROBE_SECONDS,
            check=True,
        ).stdout
    except subprocess.TimeoutExpired as e:
        raise ProbeError("ffprobe took too long to read the file.") from e
    except (OSError, subprocess.CalledProcessError) as e:
        raise ProbeError("ffprobe couldn't read the file.") from e
    try:
        return json.loads(out or "{}")
    except ValueError as e:
        raise ProbeError("ffprobe returned something unreadable.") from e


def frame_at(url: str, seconds: float, width: int = FRAME_WIDTH) -> bytes:
    """One JPEG frame, seeking over HTTP ranges (seconds per frame)."""
    try:
        return subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                f"{max(seconds, 0):.2f}",
                *INPUT_OPTIONS,
                "-i",
                url,
                "-frames:v",
                "1",
                "-vf",
                f"scale={width}:-2",
                "-f",
                "image2",
                "-c:v",
                "mjpeg",
                "pipe:1",
            ],
            capture_output=True,
            timeout=FRAME_SECONDS,
            check=True,
        ).stdout
    except subprocess.TimeoutExpired as e:
        raise ProbeError("ffmpeg took too long to read a frame.") from e
    except (OSError, subprocess.CalledProcessError) as e:
        raise ProbeError("ffmpeg couldn't read a frame.") from e


def frame_times(seconds: float, count: int) -> list[float]:
    """Evenly spread, skipping the very start and end."""
    if seconds <= 0:
        return [0.0]
    step = seconds / (count + 1)
    return [round(step * (i + 1), 2) for i in range(count)]


def frame_sheet(frames: list[bytes], columns: int = SHEET_COLUMNS) -> bytes:
    """A grid of frames an agent can look at in one image."""
    images = [Image.open(io.BytesIO(f)).convert("RGB") for f in frames if f]
    if not images:
        raise ProbeError("No frames to put on the sheet.")
    width = max(i.width for i in images)
    height = max(i.height for i in images)
    rows = (len(images) + columns - 1) // columns
    sheet = Image.new("RGB", (width * columns, height * rows), "black")
    for n, image in enumerate(images):
        sheet.paste(image, ((n % columns) * width, (n // columns) * height))
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=80)
    return out.getvalue()

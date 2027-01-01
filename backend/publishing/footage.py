"""The footage library: original recordings, kept for good
(docs/media/footage-library.md).

A recording can be tens of GB, so it is sent in parts straight to the
library's own B2 bucket with signed links. An upload code names a batch of
files for a week: the uploader (scripts/footage_upload.py) asks with it for
the links of the parts that are still missing, so a dropped connection or a
closed laptop only costs the part that was being sent. The code works only
while the sign-in or key that asked for it does.

Nothing here deletes a file.
"""

from __future__ import annotations

import contextlib
import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import date

from django.core import signing
from django.db import transaction
from django.utils import timezone

from publishing import storage
from publishing.models import Footage, FootageStatus

VIDEO_TYPES = {
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "mkv": "video/x-matroska",
}
PART_BYTES = 100 * 1024 * 1024
MAX_BYTES = 200 * 1024**3
MAX_FILES = 200
LINKS_AT_ONCE = 20
LINK_SECONDS = 60 * 60
# Long enough for a video tool to read a big file from the link.
WATCH_SECONDS = 6 * 60 * 60
CODE_SECONDS = 7 * 24 * 60 * 60
CODE_SALT = "publishing.footage-upload"


class FootageError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass(frozen=True)
class Part:
    number: int
    size: int
    etag: str = ""


class FootageStorage(storage.B2Storage):
    settings_prefix = "FOOTAGE_B2"

    def start_parts(self, key: str, content_type: str) -> str:
        reply = self._wrap(
            self.client.create_multipart_upload,
            Bucket=self.bucket,
            Key=key,
            ContentType=content_type,
        )
        return reply["UploadId"]

    def presign_part(
        self, key: str, upload_id: str, number: int, size: int
    ) -> str:
        return self.client.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "UploadId": upload_id,
                "PartNumber": number,
                "ContentLength": size,
            },
            ExpiresIn=LINK_SECONDS,
        )

    def parts(self, key: str, upload_id: str) -> list[Part]:
        """The parts B2 has. Raises StorageError when the upload is gone."""
        found, marker = [], 0
        while True:
            reply = self._wrap(
                self.client.list_parts,
                Bucket=self.bucket,
                Key=key,
                UploadId=upload_id,
                PartNumberMarker=marker,
            )
            found += [
                Part(
                    int(p["PartNumber"]), int(p["Size"]), p["ETag"].strip('"')
                )
                for p in reply.get("Parts", [])
            ]
            marker = reply.get("NextPartNumberMarker")
            if not reply.get("IsTruncated") or not marker:
                return found

    def finish_parts(self, key: str, upload_id: str, parts: list[Part]):
        self._wrap(
            self.client.complete_multipart_upload,
            Bucket=self.bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={
                "Parts": [
                    {"PartNumber": p.number, "ETag": p.etag} for p in parts
                ]
            },
        )


@dataclass
class FakeFootageStorage(storage.FakeStorage):
    """In-memory bucket with uploads in parts, for tests."""

    uploads: dict = field(default_factory=dict)  # upload id -> {number: bytes}

    def start_parts(
        self, key, content_type
    ):  # pylint: disable=unused-argument
        upload_id = f"up-{uuid.uuid4().hex}"
        self.uploads[upload_id] = {}
        return upload_id

    def presign_part(self, key, upload_id, number, size):
        return f"https://b2.test/{key}?upload={upload_id}&part={number}&size={size}"

    def _upload(self, upload_id):
        if upload_id not in self.uploads:
            raise storage.StorageError(
                "B2 refused: NoSuchUpload", "NoSuchUpload"
            )
        return self.uploads[upload_id]

    def parts(self, key, upload_id):  # pylint: disable=unused-argument
        return [
            Part(n, len(data), md5(data))
            for n, data in sorted(self._upload(upload_id).items())
        ]

    def finish_parts(self, key, upload_id, parts):
        held = self._upload(upload_id)
        self.write(key, b"".join(held[p.number] for p in parts), "")
        del self.uploads[upload_id]


def md5(data: bytes) -> str:
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


_override = None


@contextlib.contextmanager
def use_storage(fake):
    global _override  # pylint: disable=global-statement
    previous, _override = _override, fake
    try:
        yield fake
    finally:
        _override = previous


def bucket():
    if _override is not None:
        return _override
    try:
        return FootageStorage()
    except storage.StorageNotConfigured as e:
        raise FootageError("The footage bucket isn't set up yet", 503) from e


# Asking for an upload ------------------------------------------------------


def _file(row) -> dict:
    """One file of a request, checked."""
    row = row if isinstance(row, dict) else {}
    name = row.get("name")
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 300:
        raise FootageError("Each file needs its name, 300 characters at most")
    name = name.strip().replace("\\", "/")
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if extension not in VIDEO_TYPES:
        raise FootageError(f"{name}: only MP4, MOV and MKV files are kept")
    size = row.get("size")
    if isinstance(size, bool) or not isinstance(size, int):
        raise FootageError(f"{name}: size must be the file's size in bytes")
    if not 0 < size <= MAX_BYTES:
        raise FootageError(f"{name}: a file is 1 byte to 200 GB")
    return {"name": name, "extension": extension, "size": size}


@transaction.atomic
def start_upload(files, *, user, agent_key, details: dict) -> tuple[str, list]:
    """An upload code for these files, and their rows.

    Asking again for a file (the same name and size, by the same person)
    gives the same row, so it carries on where it stopped and a finished one
    isn't sent twice. Details given now only fill what is still empty.
    """
    bucket()  # refuse at once when it isn't set up
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise FootageError(f"files lists 1 to {MAX_FILES} files")
    checked = [_file(row) for row in files]
    if len({f["name"] for f in checked}) != len(checked):
        raise FootageError("Each file is listed once")
    batch = uuid.uuid4()
    # One request at a time for each person, so a file never gets two rows.
    owner = user or agent_key
    type(owner).objects.select_for_update().get(pk=owner.pk)
    mine = (
        {"added_by": user}
        if user
        else {"added_by": None, "agent_key": agent_key}
    )
    rows = []
    for f, given in zip(checked, files):
        # MariaDB ignores case here; a computer may not.
        same = Footage.objects.filter(
            file_name=f["name"], size_bytes=f["size"], **mine
        )
        row = next((r for r in same if r.file_name == f["name"]), None)
        if row is None:
            row = Footage(
                object_key=storage.new_key("footage", f["extension"]),
                file_name=f["name"],
                size_bytes=f["size"],
                content_type=VIDEO_TYPES[f["extension"]],
                added_by=user,
            )
        row.batch = batch
        row.agent_key = agent_key
        own = clean_details({"recorded_on": given.get("recorded_on")})
        for name, value in {**details, **own}.items():
            if getattr(row, name) in ("", None, []):
                setattr(row, name, value)
        row.save()
        rows.append(row)
    return signing.dumps(str(batch), salt=CODE_SALT), rows


def batch_of(code: str) -> uuid.UUID | None:
    """The batch an upload code names, or None when it may not be used."""
    try:
        batch = uuid.UUID(
            signing.loads(code, salt=CODE_SALT, max_age=CODE_SECONDS)
        )
    except (signing.BadSignature, ValueError, TypeError):
        return None
    row = (
        Footage.objects.filter(batch=batch)
        .select_related("added_by", "agent_key__grant")
        .first()
    )
    return batch if row is not None and _may_upload(row) else None


def _may_upload(row: Footage) -> bool:
    """Rights come from the sign-in or key as it is now."""
    # pylint: disable=import-outside-toplevel
    from agent_access.models import AgentMediaSettings
    from agent_access.oauth import is_admin_user

    media = AgentMediaSettings.get()
    key = row.agent_key
    if not (media.enabled and media.writes_enabled):
        return False
    if key is None or not key.is_active:
        return False
    if row.added_by is None:
        return key.can_review_media and not key.grant_id
    return row.added_by.is_active and is_admin_user(row.added_by)


# Sending the parts ---------------------------------------------------------


def expected_parts(size: int) -> list[Part]:
    count = (size + PART_BYTES - 1) // PART_BYTES
    return [
        Part(n, min(PART_BYTES, size - (n - 1) * PART_BYTES))
        for n in range(1, count + 1)
    ]


def _held(store, row: Footage) -> dict[int, Part] | None:
    """The parts B2 has of this file; None when its upload is gone."""
    if not row.upload_id:
        return None
    try:
        return {
            p.number: p for p in store.parts(row.object_key, row.upload_id)
        }
    except storage.StorageError as e:
        if e.code == "NoSuchUpload":
            return None
        raise


def _is_whole(store, row: Footage) -> bool:
    return store.size(row.object_key) == row.size_bytes


def _settle(row: Footage, md5s: list[str]) -> None:
    row.status = FootageStatus.READY
    row.upload_id = ""
    row.part_md5s = md5s
    row.uploaded_at = timezone.now()
    row.save(update_fields=["status", "upload_id", "part_md5s", "uploaded_at"])


def _ready(row: Footage) -> dict:
    return {
        "status": row.status,
        "held": [
            {"number": n, "md5": checksum}
            for n, checksum in enumerate(row.part_md5s, 1)
        ],
        "send": [],
    }


def links(row_id: int, batch: uuid.UUID, redo: list[int]) -> dict:
    """What B2 has of a file, and links for the next parts it lacks.

    `redo` names parts whose checksum differs from the file's, to send again.
    A stored file is looked for again each time: one that someone deleted in
    the storage console is sent anew, never called stored.
    """
    # Locked, so two uploaders of one file share one upload.
    with transaction.atomic(), _errors():
        row = _row(row_id, batch, lock=True)
        store = bucket()
        if row.status == FootageStatus.READY:
            if _is_whole(store, row):
                return _ready(row)
            row.status = FootageStatus.UPLOADING
            row.upload_id = ""
            row.part_md5s = []
            row.uploaded_at = None
        held = _held(store, row)
        if held is None:
            if _is_whole(store, row):
                _settle(row, [])
                return _ready(row)
            row.upload_id = store.start_parts(row.object_key, row.content_type)
            row.save()
            held = {}
    wanted = expected_parts(row.size_bytes)
    fine = {
        p.number
        for p in wanted
        if p.number in held
        and held[p.number].size == p.size
        and p.number not in redo
    }
    return {
        "status": row.status,
        "held": [{"number": n, "md5": held[n].etag} for n in sorted(fine)],
        "send": [
            {
                "number": p.number,
                "size": p.size,
                "url": store.presign_part(
                    row.object_key, row.upload_id, p.number, p.size
                ),
            }
            for p in wanted
            if p.number not in fine
        ][:LINKS_AT_ONCE],
    }


def finish(row_id: int, batch: uuid.UUID, md5s: list[str]) -> dict:
    """Put the file together, once every part matches the original's
    checksum. Answers the parts to send again when some don't.

    Joining can be slow, so no row is locked meanwhile. A second finish, or
    one whose answer was lost, finds the whole file there and settles it.
    """
    with _errors():
        row = _row(row_id, batch)
        if row.status == FootageStatus.READY:
            return {"status": row.status, "redo": []}
        store = bucket()
        md5s = [checksum.lower() for checksum in md5s]
        wanted = expected_parts(row.size_bytes)
        if len(md5s) != len(wanted):
            raise FootageError(
                f"md5s lists the {len(wanted)} parts' checksums"
            )
        held = _held(store, row)
        if held is None:
            if not _is_whole(store, row):
                return {
                    "status": row.status,
                    "redo": [p.number for p in wanted],
                }
            _settle(row, md5s)
            return {"status": row.status, "redo": []}
        redo = [
            p.number
            for p, checksum in zip(wanted, md5s)
            if p.number not in held
            or held[p.number].size != p.size
            or held[p.number].etag != checksum
        ]
        if redo:
            return {"status": row.status, "redo": redo}
        store.finish_parts(
            row.object_key, row.upload_id, [held[p.number] for p in wanted]
        )
        if not _is_whole(store, row):
            raise FootageError("The finished file has the wrong size", 502)
        _settle(row, md5s)
        return {"status": row.status, "redo": []}


def _row(row_id: int, batch: uuid.UUID, lock: bool = False) -> Footage:
    rows = Footage.objects.filter(pk=row_id, batch=batch)
    row = (rows.select_for_update() if lock else rows).first()
    if row is None:
        raise FootageError("Not a file of this upload", 404)
    return row


@contextlib.contextmanager
def _errors():
    try:
        yield
    except storage.StorageError as e:
        raise FootageError(
            f"Storage didn't answer as expected: {e}", 502
        ) from e


# Describing and finding ----------------------------------------------------

LENGTHS = {"recorded_by": 100, "solar_system": 64, "description": 2000}


def clean_details(given: dict) -> dict:
    """The details among `given`, checked; what isn't given isn't there."""
    out = {}
    for name, longest in LENGTHS.items():
        value = given.get(name)
        if value is None:
            continue
        if not isinstance(value, str) or len(value.strip()) > longest:
            raise FootageError(f"{name} is text, {longest} characters at most")
        out[name] = value.strip()
    if given.get("recorded_on") is not None:
        try:
            out["recorded_on"] = date.fromisoformat(given["recorded_on"])
        except (TypeError, ValueError) as e:
            raise FootageError("recorded_on is a date, YYYY-MM-DD") from e
    shows = given.get("shows_interface")
    if shows is not None:
        if not isinstance(shows, bool):
            raise FootageError("shows_interface is true or false")
        out["shows_interface"] = shows
    tags = given.get("tags")
    if tags is not None:
        if (
            not isinstance(tags, list)
            or len(tags) > 20
            or not all(isinstance(t, str) and 0 < len(t) <= 40 for t in tags)
        ):
            raise FootageError("tags lists up to 20 words of 40 characters")
        out["tags"] = sorted({t.strip().lower() for t in tags if t.strip()})
    return out


def summary(row: Footage) -> dict:
    return {
        "footage_id": row.pk,
        "file_name": row.file_name,
        "status": row.status,
        "size": row.size_bytes,
        "recorded_by": row.recorded_by,
        "solar_system": row.solar_system,
        "recorded_on": row.recorded_on,
        "description": row.description,
        "shows_interface": row.shows_interface,
        "tags": row.tags,
        "needs_details": not (row.recorded_by and row.description),
    }

"""The private B2 bucket, through its S3-compatible API (boto3).

The browser uploads straight into the bucket with a presigned PUT (nginx
caps request bodies at 10 MB, so files can't pass through the site). The
PUT signs the declared Content-Length, which is what holds the size limit:
B2 has no POST policy. Everything that reads a file (ffprobe, the YouTube
upload, Instagram) uses a short presigned GET or ranged reads, so no file
is ever held whole in memory.

B2 keeps old versions, and a delete without a version only hides a file,
so `delete` removes every version of the key.

Tests use `FakeStorage` through `use_storage`; nothing reaches B2.
"""

from __future__ import annotations

import contextlib
import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings

GET_SECONDS = 10 * 60
INSTAGRAM_GET_SECONDS = 60 * 60
# Long enough for a big file on a slow line; the file is checked again
# before it is published, so a late second upload cannot slip through.
PUT_SECONDS = 30 * 60


# What the bucket's CORS rules must allow: the setup page shows these to
# copy, and the Test button checks them.
def cors_rules() -> list[dict]:
    return [
        {
            "AllowedOrigins": [settings.WEB_LINK_URL.rstrip("/")],
            "AllowedMethods": ["PUT"],
            "AllowedHeaders": ["content-type"],
            "ExposeHeaders": ["etag"],
            "MaxAgeSeconds": 3600,
        }
    ]


LIFECYCLE_RULES = [
    {
        "fileNamePrefix": "",
        "daysFromUploadingToHiding": None,
        "daysFromHidingToDeleting": 1,
        "daysFromStartingToCancelingUnfinishedLargeFiles": 1,
    }
]


class StorageNotConfigured(Exception):
    pass


class StorageError(Exception):
    def __init__(self, message: str = "", code: str = ""):
        super().__init__(message)
        self.code = code  # B2's own error code, e.g. NoSuchUpload


def new_key(prefix: str, extension: str) -> str:
    return f"{prefix}/{uuid.uuid4().hex}.{extension.lstrip('.').lower()}"


def configured(settings_prefix: str = "PUBLISHING_B2") -> bool:
    return all(
        getattr(settings, f"{settings_prefix}_{name}", "")
        for name in ("ENDPOINT", "KEY_ID", "APPLICATION_KEY", "BUCKET")
    )


class B2Storage:
    settings_prefix = "PUBLISHING_B2"

    def _setting(self, name: str) -> str:
        return getattr(settings, f"{self.settings_prefix}_{name}", "")

    def __init__(self):
        if not configured(self.settings_prefix):
            raise StorageNotConfigured("The B2 bucket settings are not set")
        # pylint: disable=import-outside-toplevel
        import boto3
        from botocore.config import Config

        self.bucket = self._setting("BUCKET")
        self.client = boto3.client(
            "s3",
            endpoint_url=self._setting("ENDPOINT"),
            region_name=self._setting("REGION") or None,
            aws_access_key_id=self._setting("KEY_ID"),
            aws_secret_access_key=self._setting("APPLICATION_KEY"),
            config=Config(
                signature_version="s3v4",
                connect_timeout=10,
                read_timeout=60,
                retries={"max_attempts": 3},
            ),
        )

    def _wrap(self, call, *args, **kwargs):
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            return call(*args, **kwargs)
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            raise StorageError(f"B2 refused: {code or e}", code) from e
        except BotoCoreError as e:
            raise StorageError(f"B2 unreachable: {e}") from e

    def presign_put(self, key: str, content_type: str, size: int) -> str:
        return self.client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ContentType": content_type,
                "ContentLength": size,
            },
            ExpiresIn=PUT_SECONDS,
        )

    def presign_get(self, key: str, seconds: int = GET_SECONDS) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=seconds,
        )

    def size(self, key: str) -> int | None:
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import ClientError

        try:
            head = self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
                return None
            raise StorageError(f"B2 refused: {e}") from e
        return int(head["ContentLength"])

    def etag(self, key: str) -> str | None:
        """The object's ETag (changes when its bytes are replaced)."""
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import ClientError

        try:
            head = self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
                return None
            raise StorageError(f"B2 refused: {e}") from e
        return str(head.get("ETag") or "").strip('"')

    def read_range(self, key: str, start: int, end: int) -> bytes:
        """Bytes start..end inclusive."""
        reply = self._wrap(
            self.client.get_object,
            Bucket=self.bucket,
            Key=key,
            Range=f"bytes={start}-{end}",
        )
        return self._wrap(reply["Body"].read)

    def read(self, key: str, max_bytes: int) -> bytes:
        size = self.size(key)
        if size is None:
            raise StorageError(f"{key} is not in the bucket")
        if size > max_bytes:
            raise StorageError(f"{key} is larger than {max_bytes} bytes")
        if size == 0:
            return b""
        return self.read_range(key, 0, size - 1)

    def write(self, key: str, data: bytes, content_type: str) -> None:
        self._wrap(
            self.client.put_object,
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def upload_stream(self, key: str, stream, content_type: str) -> None:
        self._wrap(
            self.client.upload_fileobj,
            stream,
            self.bucket,
            key,
            ExtraArgs={"ContentType": content_type},
        )

    def delete(self, key: str) -> None:
        if not key:
            return
        versions = self._wrap(
            self.client.list_object_versions, Bucket=self.bucket, Prefix=key
        )
        doomed = [
            {"Key": v["Key"], "VersionId": v["VersionId"]}
            for group in ("Versions", "DeleteMarkers")
            for v in versions.get(group, [])
            if v["Key"] == key
        ]
        if doomed:
            self._wrap(
                self.client.delete_objects,
                Bucket=self.bucket,
                Delete={"Objects": doomed, "Quiet": True},
            )

    def keys_older_than(self, when: datetime) -> list[str]:
        """Every key last written before `when`, across all pages."""
        keys, token = [], None
        while True:
            kwargs = {"Bucket": self.bucket, "MaxKeys": 1000}
            if token:
                kwargs["ContinuationToken"] = token
            reply = self._wrap(self.client.list_objects_v2, **kwargs)
            keys += [
                o["Key"]
                for o in reply.get("Contents", [])
                if o["LastModified"] < when
            ]
            token = reply.get("NextContinuationToken")
            if not reply.get("IsTruncated") or not token:
                return keys

    def cors_problem(self) -> str:
        try:
            rules = self._wrap(
                self.client.get_bucket_cors, Bucket=self.bucket
            ).get("CORSRules", [])
        except StorageError as e:
            return f"Couldn't read the bucket's CORS rules ({e})"
        for rule in rules:
            if "PUT" in rule.get("AllowedMethods", []) and any(
                o in ("*", settings.WEB_LINK_URL)
                for o in rule.get("AllowedOrigins", [])
            ):
                return ""
        return f"No CORS rule lets {settings.WEB_LINK_URL} PUT into the bucket"


@dataclass
class FakeStorage:
    """In-memory storage for tests."""

    objects: dict = field(default_factory=dict)
    deleted: list = field(default_factory=list)
    # When each key was written; keys put in `objects` by hand count as old.
    written: dict = field(default_factory=dict)
    cors_ok: bool = True

    def presign_put(self, key, content_type, size):
        return f"https://b2.test/{key}?put&type={content_type}&size={size}"

    def presign_get(self, key, seconds=GET_SECONDS):
        return f"https://b2.test/{key}?get&expires={seconds}"

    def size(self, key):
        data = self.objects.get(key)
        return None if data is None else len(data)

    def etag(self, key):
        data = self.objects.get(key)
        return (
            None
            if data is None
            else hashlib.md5(data, usedforsecurity=False).hexdigest()
        )

    def read_range(self, key, start, end):
        return self.objects[key][start : end + 1]

    def read(self, key, max_bytes):
        if key not in self.objects:
            raise StorageError(f"{key} is not in the bucket")
        if len(self.objects[key]) > max_bytes:
            raise StorageError(f"{key} is larger than {max_bytes} bytes")
        return self.objects[key]

    def write(
        self, key, data, content_type
    ):  # pylint: disable=unused-argument
        self.objects[key] = bytes(data)
        self.written[key] = utc_now()

    def upload_stream(
        self, key, stream, content_type
    ):  # pylint: disable=unused-argument
        self.objects[key] = stream.read()
        self.written[key] = utc_now()

    def delete(self, key):
        if key:
            self.objects.pop(key, None)
            self.deleted.append(key)

    def keys_older_than(self, when):
        return [
            key
            for key in self.objects
            if key not in self.written or self.written[key] < when
        ]

    def cors_problem(self):
        return "" if self.cors_ok else "No CORS rule"


_override = None


@contextlib.contextmanager
def use_storage(fake):
    global _override  # pylint: disable=global-statement
    previous, _override = _override, fake
    try:
        yield fake
    finally:
        _override = previous


def storage():
    if _override is not None:
        return _override
    return B2Storage()


def self_test() -> str:
    """Write, read and delete a small file, and check CORS. "" when fine."""
    try:
        bucket = storage()
        key = f"setup-check/{uuid.uuid4().hex}.txt"
        bucket.write(key, b"publishing-check", "text/plain")
        if bucket.read(key, 1024) != b"publishing-check":
            return "The file read back differently"
        bucket.delete(key)
        return bucket.cors_problem()
    except (StorageNotConfigured, StorageError) as e:
        return str(e)


def utc_now() -> datetime:
    return datetime.now(dt_timezone.utc)


def stale_cutoff(days: int = 30) -> datetime:
    return utc_now() - timedelta(days=days)

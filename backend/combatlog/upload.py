"""Read the combat log out of an upload, up to a size limit."""

import io
import struct
import zipfile
import zlib

# A long session's log is a few megabytes, at about 200 bytes a line. The
# analyser keeps every line in memory, so both are limited, and a compressed
# upload is inflated no further than one byte past the size limit.
MAX_LOG_BYTES = 8 * 1024 * 1024
MAX_LOG_LINES = 100_000
TOO_LARGE = "This combat log is too large: the limit is 8 MB."
TOO_LONG = "This combat log is too long: the limit is 100,000 lines."

# Every character `str.splitlines` ends a line at; "\r\n" ends one line.
LINE_ENDS = "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"

GZIP_FORMAT = zlib.MAX_WBITS | 16
# A gzip file is one member, or a few joined. Starting a member copies the
# rest of the upload, so thousands of empty ones would cost seconds.
MAX_GZIP_MEMBERS = 100
# zipfile inflates these two with a limit on what one read returns.
ZIP_METHODS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
ZIP_ENCRYPTED = 0x1
# What zipfile raises on an archive that is damaged, or built to break it.
ZIP_ERRORS = (
    zipfile.BadZipFile,
    zlib.error,
    struct.error,
    EOFError,
    NotImplementedError,
    OSError,
    OverflowError,
    RuntimeError,
    ValueError,
)


class UnreadableLog(ValueError):
    """The upload is not a combat log this site can read; the text says why."""


class LogTooLarge(UnreadableLog):
    """The log is over the size or line limit."""


def read_log(content_type: str, body: bytes) -> str:
    """The log text in an upload. Raises `UnreadableLog` with the reason."""
    if content_type == "text/plain":
        raw = body
    elif content_type == "application/zip":
        raw = _unzip(body)
    elif content_type == "application/gzip":
        raw = _gunzip(body)
    else:
        raise UnreadableLog(f"Content type not supported: {content_type}")

    if len(raw) > MAX_LOG_BYTES:
        raise LogTooLarge(TOO_LARGE)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise UnreadableLog("This combat log is not UTF-8 text.") from error
    if line_count(text) > MAX_LOG_LINES:
        raise LogTooLarge(TOO_LONG)
    return text


def line_count(text: str) -> int:
    """How many lines the analyser's `str.splitlines` gives, not built."""
    ends = sum(text.count(end) for end in LINE_ENDS) - text.count("\r\n")
    return ends + (1 if text and text[-1] not in LINE_ENDS else 0)


def _gunzip(body: bytes) -> bytes:
    """The inflated bytes of a gzip file, which may hold several members."""
    chunks = []
    room = MAX_LOG_BYTES + 1
    data = body
    while data:
        if len(chunks) == MAX_GZIP_MEMBERS:
            raise UnreadableLog("This gzip file is in too many parts.")
        member = zlib.decompressobj(GZIP_FORMAT)
        try:
            chunk = member.decompress(data, room)
        except zlib.error as error:
            raise UnreadableLog("This upload is not a gzip file.") from error
        chunks.append(chunk)
        room -= len(chunk)
        if room <= 0:
            raise LogTooLarge(TOO_LARGE)
        if not member.eof:
            raise UnreadableLog("This gzip file is cut short.")
        data = member.unused_data.lstrip(b"\0")
    return b"".join(chunks)


def _unzip(body: bytes) -> bytes:
    """The inflated bytes of the first file in a zip archive."""
    try:
        return _first_zip_file(body)
    except UnreadableLog:
        raise
    except ZIP_ERRORS as error:
        raise UnreadableLog("This upload is not a zip file.") from error


def _first_zip_file(body: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = [e for e in archive.infolist() if not e.filename.endswith("/")]
        if not files:
            raise UnreadableLog("This zip file has no log in it.")
        entry = files[0]
        if (
            entry.compress_type not in ZIP_METHODS
            or entry.flag_bits & ZIP_ENCRYPTED
        ):
            raise UnreadableLog(
                "This zip file is encrypted or packed in a way this site"
                " can't read."
            )
        if entry.file_size > MAX_LOG_BYTES:
            raise LogTooLarge(TOO_LARGE)
        with archive.open(entry) as file:
            return file.read(MAX_LOG_BYTES + 1)

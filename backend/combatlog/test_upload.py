"""Reading the log out of an upload: plain text, gzip and zip, within limits."""

import gzip
import io
import struct
import tracemalloc
import zipfile

from django.test import SimpleTestCase

from app.testing import time_limit

from .upload import (
    LINE_ENDS,
    MAX_GZIP_MEMBERS,
    MAX_LOG_BYTES,
    MAX_LOG_LINES,
    TOO_LARGE,
    TOO_LONG,
    LogTooLarge,
    UnreadableLog,
    line_count,
    read_log,
)

LOG = "[ 2024.01.01 09:00:00 ] (combat) 567 to Bad Guy - Pea Shooter - Hits\n"


def bomb() -> bytes:
    """Four times the size limit; it packs down to a few kilobytes."""
    return b"\0" * (4 * MAX_LOG_BYTES)


def zipped(*files, method=zipfile.ZIP_DEFLATED) -> bytes:
    """A zip archive of (name, bytes) files, in order."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", method) as archive:
        for name, data in files:
            archive.writestr(name, data)
    return buffer.getvalue()


def patched(body: bytes, *changes: tuple[int, bytes]) -> bytes:
    """`body` with the bytes at each (offset, bytes) written over."""
    changed = bytearray(body)
    for at, new in changes:
        changed[at : at + len(new)] = new
    return bytes(changed)


def each_changed_byte(body: bytes):
    """`body` with one byte changed, for every byte and a few values."""
    for at, old in enumerate(body):
        for new in {0x00, 0xFF, old ^ 0x01, old ^ 0x80} - {old}:
            yield patched(body, (at, bytes([new])))


def outcomes(content_type: str, bodies) -> set[str]:
    """What `read_log` did with each body. Any other error fails the test."""
    seen = set()
    for body in bodies:
        try:
            read_log(content_type, body)
            seen.add("read")
        except UnreadableLog:
            seen.add("refused")
    return seen


def peak_memory(call) -> int:
    """Bytes Python allocated at the peak of `call`, which must raise."""
    tracemalloc.start()
    try:
        call()
    except UnreadableLog:
        pass
    finally:
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    return peak


class ReadPlainTextTest(SimpleTestCase):
    def test_plain_text_comes_back_as_it_is(self):
        self.assertEqual(LOG, read_log("text/plain", LOG.encode()))

    def test_an_empty_upload_is_an_empty_log(self):
        self.assertEqual("", read_log("text/plain", b""))

    def test_other_content_types_are_refused(self):
        with self.assertRaisesMessage(UnreadableLog, "application/json"):
            read_log("application/json", b"{}")

    def test_text_that_is_not_utf8_is_refused(self):
        with self.assertRaisesMessage(UnreadableLog, "not UTF-8"):
            read_log("text/plain", b"\xff\xfe5\x006\x007\x00")

    def test_a_log_at_the_size_limit_is_read(self):
        text = read_log("text/plain", b"a" * MAX_LOG_BYTES)
        self.assertEqual(MAX_LOG_BYTES, len(text))

    def test_a_log_one_byte_over_the_size_limit_is_refused(self):
        with self.assertRaisesMessage(LogTooLarge, TOO_LARGE):
            read_log("text/plain", b"a" * (MAX_LOG_BYTES + 1))

    def test_a_log_at_the_line_limit_is_read(self):
        text = read_log("text/plain", b"a\n" * MAX_LOG_LINES)
        self.assertEqual(MAX_LOG_LINES, len(text.splitlines()))

    def test_a_log_one_line_over_the_line_limit_is_refused(self):
        with self.assertRaisesMessage(LogTooLarge, TOO_LONG):
            read_log("text/plain", b"a\n" * (MAX_LOG_LINES + 1))

    def test_lines_count_however_they_are_ended(self):
        """The analyser also splits on these, so they count as lines."""
        for ending in ("\r", "\r\n", "\x0b", "\x0c", "\x85", " "):
            body = ("a" + ending).encode() * (MAX_LOG_LINES + 1)
            with self.subTest(ending=ending):
                with self.assertRaisesMessage(LogTooLarge, TOO_LONG):
                    read_log("text/plain", body)

    def test_lines_are_counted_as_the_analyser_splits_them(self):
        texts = ["", "a", "a\n", "a\nb", "a\r\nb\r\n", "\r\n", "\n\r", "a\rb"]
        texts += [f"a{end}b" for end in LINE_ENDS]
        texts += [f"a{end}" for end in LINE_ENDS]
        texts += ["a\x1fb", "a\u2027b", "a b\tc"]
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(len(text.splitlines()), line_count(text))

    def test_a_log_of_very_short_lines_is_refused_without_building_them(self):
        body = b"ab\n" * (MAX_LOG_BYTES // 3)
        with self.assertRaisesMessage(LogTooLarge, TOO_LONG):
            read_log("text/plain", body)
        peak = peak_memory(lambda: read_log("text/plain", body))
        self.assertLess(peak, 3 * MAX_LOG_BYTES)


class ReadGzipTest(SimpleTestCase):
    def test_gzip_is_inflated(self):
        body = gzip.compress(LOG.encode())
        self.assertEqual(LOG, read_log("application/gzip", body))

    def test_an_empty_gzip_upload_is_an_empty_log(self):
        self.assertEqual("", read_log("application/gzip", b""))
        self.assertEqual("", read_log("application/gzip", gzip.compress(b"")))

    def test_several_gzip_members_are_joined(self):
        body = gzip.compress(b"one\n") + gzip.compress(b"two\n")
        self.assertEqual("one\ntwo\n", read_log("application/gzip", body))

    def test_zero_padding_after_the_gzip_data_is_ignored(self):
        body = gzip.compress(LOG.encode()) + b"\0" * 512
        self.assertEqual(LOG, read_log("application/gzip", body))

    def test_gzip_at_the_size_limit_is_read(self):
        body = gzip.compress(b"a" * MAX_LOG_BYTES)
        self.assertEqual(
            MAX_LOG_BYTES, len(read_log("application/gzip", body))
        )

    def test_gzip_one_byte_over_the_size_limit_is_refused(self):
        body = gzip.compress(b"a" * (MAX_LOG_BYTES + 1))
        with self.assertRaisesMessage(LogTooLarge, TOO_LARGE):
            read_log("application/gzip", body)

    def test_a_small_gzip_upload_is_not_inflated_past_the_limit(self):
        body = gzip.compress(bomb())
        self.assertLess(len(body), 100_000)
        with time_limit(30):
            with self.assertRaisesMessage(LogTooLarge, TOO_LARGE):
                read_log("application/gzip", body)
            peak = peak_memory(lambda: read_log("application/gzip", body))
        self.assertLess(peak, 3 * MAX_LOG_BYTES)

    def test_gzip_members_are_limited_together(self):
        half = gzip.compress(b"a" * (MAX_LOG_BYTES // 2 + 1))
        with self.assertRaisesMessage(LogTooLarge, TOO_LARGE):
            read_log("application/gzip", half + half)

    def test_gzip_cut_short_is_refused(self):
        body = gzip.compress(LOG.encode() * 50)
        with self.assertRaisesMessage(UnreadableLog, "cut short"):
            read_log("application/gzip", body[: len(body) // 2])

    def test_gzip_with_a_wrong_checksum_is_refused(self):
        body = bytearray(gzip.compress(LOG.encode()))
        body[-8] ^= 0xFF
        with self.assertRaisesMessage(UnreadableLog, "not a gzip file"):
            read_log("application/gzip", bytes(body))

    def test_bytes_that_are_not_gzip_are_refused(self):
        with self.assertRaisesMessage(UnreadableLog, "not a gzip file"):
            read_log("application/gzip", LOG.encode())

    def test_gzip_followed_by_other_bytes_is_refused(self):
        body = gzip.compress(LOG.encode()) + b"not gzip"
        with self.assertRaisesMessage(UnreadableLog, "not a gzip file"):
            read_log("application/gzip", body)

    def test_gzip_in_as_many_members_as_allowed_is_read(self):
        body = gzip.compress(b"a\n") * MAX_GZIP_MEMBERS
        self.assertEqual(
            "a\n" * MAX_GZIP_MEMBERS, read_log("application/gzip", body)
        )

    def test_gzip_in_too_many_members_is_refused(self):
        body = gzip.compress(b"a\n") * (MAX_GZIP_MEMBERS + 1)
        with self.assertRaisesMessage(UnreadableLog, "too many parts"):
            read_log("application/gzip", body)

    def test_a_long_run_of_empty_gzip_members_is_refused_at_once(self):
        """As many empty members as a 2.5 MB request body holds."""
        body = gzip.compress(b"") * 125_000
        with time_limit(30):
            with self.assertRaisesMessage(UnreadableLog, "too many parts"):
                read_log("application/gzip", body)

    def test_a_changed_byte_in_a_gzip_upload_is_read_or_refused(self):
        bodies = each_changed_byte(gzip.compress(LOG.encode()))
        self.assertEqual(
            {"read", "refused"}, outcomes("application/gzip", bodies)
        )


class ReadZipTest(SimpleTestCase):
    def test_the_first_file_in_a_zip_is_read(self):
        body = zipped(("fight.txt", LOG.encode()), ("other.txt", b"other"))
        self.assertEqual(LOG, read_log("application/zip", body))

    def test_a_stored_file_is_read(self):
        body = zipped(("fight.txt", LOG.encode()), method=zipfile.ZIP_STORED)
        self.assertEqual(LOG, read_log("application/zip", body))

    def test_a_folder_entry_is_skipped(self):
        body = zipped(("logs/", b""), ("logs/fight.txt", LOG.encode()))
        self.assertEqual(LOG, read_log("application/zip", body))

    def test_a_zip_with_no_file_is_refused(self):
        for body in (zipped(), zipped(("logs/", b""))):
            with self.assertRaisesMessage(UnreadableLog, "no log in it"):
                read_log("application/zip", body)

    def test_bytes_that_are_not_a_zip_are_refused(self):
        for body in (b"", LOG.encode(), gzip.compress(LOG.encode())):
            with self.assertRaisesMessage(UnreadableLog, "not a zip file"):
                read_log("application/zip", body)

    def test_a_zip_cut_short_is_refused(self):
        body = zipped(("fight.txt", LOG.encode() * 50))
        with self.assertRaisesMessage(UnreadableLog, "not a zip file"):
            read_log("application/zip", body[: len(body) // 2])

    def test_a_zip_with_damaged_data_is_refused(self):
        body = bytearray(zipped(("fight.txt", LOG.encode() * 50)))
        start = body.index(b"fight.txt") + len(b"fight.txt")
        body[start : start + 8] = b"\xff" * 8
        with self.assertRaisesMessage(UnreadableLog, "not a zip file"):
            read_log("application/zip", bytes(body))

    def test_a_zip_file_at_the_size_limit_is_read(self):
        body = zipped(("fight.txt", b"a" * MAX_LOG_BYTES))
        self.assertEqual(MAX_LOG_BYTES, len(read_log("application/zip", body)))

    def test_a_zip_file_over_the_size_limit_is_refused(self):
        body = zipped(("fight.txt", b"a" * (MAX_LOG_BYTES + 1)))
        with self.assertRaisesMessage(LogTooLarge, TOO_LARGE):
            read_log("application/zip", body)

    def test_a_small_zip_upload_is_not_inflated_past_the_limit(self):
        body = zipped(("fight.txt", bomb()))
        self.assertLess(len(body), 100_000)
        with time_limit(30):
            peak = peak_memory(lambda: read_log("application/zip", body))
        self.assertLess(peak, 3 * MAX_LOG_BYTES)

    def test_a_zip_that_understates_its_size_is_cut_at_that_size(self):
        """The size in the archive's index is the uploader's word for it."""
        body = zipped(("fight.txt", bomb()))
        true_size = len(bomb()).to_bytes(4, "little")
        claimed = (10).to_bytes(4, "little")
        self.assertEqual(2, body.count(true_size))
        with time_limit(30):
            peak = peak_memory(
                lambda: read_log(
                    "application/zip", body.replace(true_size, claimed)
                )
            )
        self.assertLess(peak, 3 * MAX_LOG_BYTES)

    def test_other_zip_packing_is_refused(self):
        """bzip2 and LZMA are inflated without a limit, so they are not read."""
        for method in (zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):
            body = zipped(("fight.txt", bomb()), method=method)
            with self.subTest(method=method):
                with time_limit(30):
                    peak = peak_memory(
                        lambda body=body: read_log("application/zip", body)
                    )
                self.assertLess(peak, 3 * MAX_LOG_BYTES)
                with self.assertRaisesMessage(UnreadableLog, "can't read"):
                    read_log("application/zip", body)

    def test_an_encrypted_zip_is_refused(self):
        body = bytearray(zipped(("fight.txt", LOG.encode())))
        # The flags follow the version fields of each header for the file.
        body[body.index(b"PK\x03\x04") + 6] |= 0x1
        body[body.index(b"PK\x01\x02") + 8] |= 0x1
        with self.assertRaisesMessage(UnreadableLog, "encrypted"):
            read_log("application/zip", bytes(body))

    def test_a_zip_this_site_can_not_unpack_is_refused(self):
        """Archives zipfile gives up on part-way, each in its own way."""
        body = zipped(("fight.txt", LOG.encode()))
        entry = body.index(b"PK\x01\x02")  # the file's row in the index
        end = body.rindex(b"PK\x05\x06")  # where the index is said to be
        flags = body[entry + 8]
        index_at = struct.unpack_from("<L", body, end + 16)[0]
        cases = {
            "needs a newer zip version": [(entry + 6, bytes([99]))],
            "patched data": [(entry + 8, bytes([flags | 0x20]))],
            "strong encryption": [(entry + 8, bytes([flags | 0x40]))],
            "a name that is not the UTF-8 it claims": [
                (entry + 9, bytes([body[entry + 9] | 0x08])),
                (entry + 46, b"\xff"),
            ],
            "an index that is not where it says": [
                (end + 16, struct.pack("<L", index_at + 50))
            ],
        }
        for case, changes in cases.items():
            with self.subTest(case=case):
                with self.assertRaisesMessage(UnreadableLog, "not a zip"):
                    read_log("application/zip", patched(body, *changes))

    def test_a_zip_whose_file_is_said_to_start_past_any_file_is_refused(self):
        """A zip64 field can put the file's start beyond what a seek takes."""
        body = bytearray(zipped(("fight.txt", LOG.encode())))
        entry = body.index(b"PK\x01\x02")
        name_length = struct.unpack_from("<H", body, entry + 28)[0]
        zip64 = struct.pack("<HHQ", 0x0001, 8, 2**64 - 1)
        struct.pack_into("<H", body, entry + 30, len(zip64))
        struct.pack_into("<L", body, entry + 42, 0xFFFFFFFF)
        after_name = entry + 46 + name_length
        body[after_name:after_name] = zip64
        end = body.rindex(b"PK\x05\x06")
        index_size = struct.unpack_from("<L", body, end + 12)[0]
        struct.pack_into("<L", body, end + 12, index_size + len(zip64))
        with self.assertRaisesMessage(UnreadableLog, "not a zip"):
            read_log("application/zip", bytes(body))

    def test_a_changed_byte_in_a_zip_upload_is_read_or_refused(self):
        for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            body = zipped(
                ("logs/", b""), ("fight.txt", LOG.encode()), method=method
            )
            with self.subTest(method=method):
                self.assertEqual(
                    {"read", "refused"},
                    outcomes("application/zip", each_changed_byte(body)),
                )

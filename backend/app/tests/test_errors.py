"""ErrorResponse logs 4xx at warning and 5xx at error."""

import logging

from django.test import SimpleTestCase

from app.errors import ErrorResponse


class ErrorResponseLogTestCase(SimpleTestCase):
    def test_warn_logs_at_warning(self):
        with self.assertLogs("app.errors", level="WARNING") as logs:
            response = ErrorResponse.warn(
                "Not currently in a fleet", RuntimeError("not in a fleet")
            )
        self.assertEqual(response.detail, "Not currently in a fleet")
        self.assertTrue(response.id)
        self.assertEqual(
            [record.levelno for record in logs.records], [logging.WARNING]
        )
        self.assertIn(response.id, logs.output[0])

    def test_log_stays_at_error(self):
        with self.assertLogs("app.errors", level="WARNING") as logs:
            ErrorResponse.log("Error refreshing MOTD", "details")
        self.assertEqual(
            [record.levelno for record in logs.records], [logging.ERROR]
        )
        self.assertIn("details", logs.output[0])

    def test_no_4xx_call_site_logs_at_error(self):
        """Every `return 4xx, ErrorResponse.log(...)` should be `.warn`."""
        # pylint: disable=import-outside-toplevel
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        pattern = re.compile(r"return 4\d\d, ErrorResponse\.log\(")
        offenders = [
            str(path.relative_to(root))
            for path in root.rglob("*.py")
            if "tests" not in path.parts
            and pattern.search(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(offenders, [])

"""Unit tests for the Sentry before_send filter."""

from unittest import TestCase

from app.monitoring import before_send as _sentry_before_send


class SentryBeforeSendTestCase(TestCase):
    def test_drops_esi_refresh_impossible(self):
        event = {
            "logger": "esi.models",
            "logentry": {
                "message": "Refresh impossible for <Token>: InvalidGrantError"
            },
        }
        self.assertIsNone(_sentry_before_send(event, {}))

    def test_keeps_other_esi_models_errors(self):
        event = {
            "logger": "esi.models",
            "logentry": {"message": "Something else failed"},
        }
        self.assertIs(event, _sentry_before_send(event, {}))

    def test_keeps_non_esi_loggers(self):
        event = {
            "logger": "groups.tasks",
            "logentry": {"message": "Refresh impossible for someone"},
        }
        self.assertIs(event, _sentry_before_send(event, {}))


class SentryBeforeSendLogTestCase(TestCase):
    """before_send doesn't see Sentry Logs; the same rule must drop them."""

    def _log(self, logger_name, body):
        return {
            "severity_text": "error",
            "body": body,
            "attributes": {"logger.name": logger_name},
        }

    def test_drops_esi_refresh_impossible_log(self):
        # pylint: disable=import-outside-toplevel
        from app.monitoring import before_send_log

        log = self._log(
            "esi.models", "Refresh impossible for <Token>: InvalidGrantError"
        )
        self.assertIsNone(before_send_log(log, {}))

    def test_keeps_other_logs(self):
        # pylint: disable=import-outside-toplevel
        from app.monitoring import before_send_log

        other = self._log("esi.models", "Something else failed")
        self.assertIs(other, before_send_log(other, {}))
        elsewhere = self._log("groups.tasks", "Refresh impossible for x")
        self.assertIs(elsewhere, before_send_log(elsewhere, {}))

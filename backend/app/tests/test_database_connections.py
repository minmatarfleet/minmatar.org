"""The default database reuses its connection between requests (#3529)."""

import ast
import os
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from app.celery import app as celery_app
from app.settings_env import (
    DEFAULT_DB_CONN_MAX_AGE,
    database_connection_options,
)

SETTINGS_EXAMPLE = Path(__file__).resolve().parents[1] / "settings.py.example"


def _options(environ):
    with patch.dict(os.environ, environ, clear=True):
        return database_connection_options()


class DatabaseConnectionOptionsTestCase(SimpleTestCase):
    def test_connections_live_sixty_seconds_by_default(self):
        self.assertEqual(DEFAULT_DB_CONN_MAX_AGE, 60)
        self.assertEqual(_options({})["CONN_MAX_AGE"], 60)
        self.assertEqual(_options({"DB_CONN_MAX_AGE": ""})["CONN_MAX_AGE"], 60)

    def test_environment_overrides_the_age(self):
        self.assertEqual(
            _options({"DB_CONN_MAX_AGE": "300"})["CONN_MAX_AGE"], 300
        )
        # 0 turns reuse off: a connection per request, as before.
        self.assertEqual(_options({"DB_CONN_MAX_AGE": "0"})["CONN_MAX_AGE"], 0)

    def test_negative_age_never_means_forever(self):
        # Django reads None as "never close"; a typo must not get there.
        self.assertEqual(
            _options({"DB_CONN_MAX_AGE": "-1"})["CONN_MAX_AGE"], 0
        )

    def test_health_checks_are_always_on(self):
        for environ in ({}, {"DB_CONN_MAX_AGE": "0"}):
            self.assertIs(_options(environ)["CONN_HEALTH_CHECKS"], True)

    def test_deployed_settings_apply_them_to_the_default_database(self):
        """settings.py.example is what the Dockerfile deploys."""
        tree = ast.parse(SETTINGS_EXAMPLE.read_text())
        databases = next(
            node.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "DATABASES"
                for target in node.targets
            )
        )
        default = dict(
            zip((key.value for key in databases.keys), databases.values)
        )["default"]
        unpacked = [
            value.func.id
            for key, value in zip(default.keys, default.values)
            if key is None and isinstance(value, ast.Call)
        ]
        self.assertEqual(unpacked, ["database_connection_options"])


class CeleryConnectionsTestCase(SimpleTestCase):
    def test_workers_close_their_connection_after_each_task(self):
        """Celery's Django fixup closes the connection around every task
        unless CELERY_DB_REUSE_MAX is set. Setting it would make all 58
        worker processes hold a connection while idle: redo the arithmetic
        in docs/architecture/deploys.md first."""
        self.assertIsNone(celery_app.conf.get("CELERY_DB_REUSE_MAX"))

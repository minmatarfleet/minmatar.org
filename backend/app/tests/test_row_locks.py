"""
Row locks have to work on production's database.

Tests run on SQLite, where Django drops ``select_for_update`` altogether.
Production is MariaDB, where ``of=`` and ``no_key=`` raise NotSupportedError.
Lock the row alone instead: ``select_related`` would lock the joined rows too.
"""

from __future__ import annotations

import ast
from pathlib import Path

from django.test import SimpleTestCase

BACKEND = Path(__file__).resolve().parents[2]
SKIP_DIRS = {"migrations", "tests", "node_modules"}
UNSUPPORTED = {"of", "no_key"}


def unsupported_locks(source: str) -> list[int]:
    """The lines that ask for a lock MariaDB refuses."""
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "select_for_update"
        and any(keyword.arg in UNSUPPORTED for keyword in node.keywords)
    ]


class RowLockTestCase(SimpleTestCase):
    def test_no_lock_mariadb_refuses(self):
        found = []
        for path in sorted(BACKEND.rglob("*.py")):
            rel = path.relative_to(BACKEND)
            if any(
                part in SKIP_DIRS or part.startswith(".") for part in rel.parts
            ):
                continue
            source = path.read_text(encoding="utf-8")
            if "select_for_update" not in source:
                continue
            found += [f"{rel}:{line}" for line in unsupported_locks(source)]
        self.assertEqual(
            [],
            found,
            "MariaDB refuses of= and no_key=. Use select_for_update() without "
            "select_related. See app/tests/test_row_locks.py.",
        )

    def test_finds_the_options_and_leaves_plain_locks(self):
        source = (
            "A.objects.select_for_update().get(pk=1)\n"
            "A.objects.select_for_update(skip_locked=True).first()\n"
            "A.objects.select_for_update(of=('self',)).get(pk=1)\n"
            "A.objects.select_for_update(no_key=True).get(pk=1)\n"
        )
        self.assertEqual([3, 4], unsupported_locks(source))

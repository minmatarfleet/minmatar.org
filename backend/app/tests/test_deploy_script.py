"""
The order in which ``scripts/deploy.sh`` replaces production services.

A Celery worker that receives a task it doesn't know discards the message
(``KeyError`` in ``on_task_received``). On 2026-12-15 the new app queued
``campaigns.tasks.refresh_campaign_active_pilots`` minutes after the release
that added it, while ``celery-campaigns`` still ran the previous release, and
the refresh was lost. So the workers restart before app rolls out.

The script runs against a stand-in ``docker`` that records each call and
answers the few queries the script makes.
"""

import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

REPO = Path(settings.BASE_DIR).parent
DEPLOY = REPO / "scripts" / "deploy.sh"

SERVICES = [
    "edge",
    "app",
    "beat",
    "celery",
    "celery-campaigns",
    "celery-industry",
    "frontend",
    "rust",
    "bot",
    "redis",
]
WORKERS = ["celery", "celery-campaigns", "celery-industry"]

FAKE_DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$DOCKER_LOG"
case "$*" in
    "compose ps --quiet edge") echo edge-id ;;
    "compose config --services") printf '%s\\n' $FAKE_SERVICES ;;
    "rollout "*) [ -z "$FAIL_ROLLOUT" ] || exit 1 ;;
esac
exit 0
"""

FAKE_SHA256SUM = "#!/usr/bin/env bash\nexit 0\n"


def _executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@skipUnless(DEPLOY.exists(), "scripts/ is outside the image")
@skipUnless(shutil.which("bash"), "needs bash")
class DeployOrderTests(SimpleTestCase):
    def deploy(self, fail_rollout=False) -> tuple[list[str], str]:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            _executable(bin_dir / "docker", FAKE_DOCKER)
            # The pinned docker-rollout checksum can't match a stand-in.
            _executable(bin_dir / "sha256sum", FAKE_SHA256SUM)
            plugins = tmp / "docker" / "cli-plugins"
            plugins.mkdir(parents=True)
            _executable(plugins / "docker-rollout", "#!/bin/sh\n")
            log = tmp / "docker.log"
            status = tmp / "status"
            env = {
                **os.environ,
                "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
                "DOCKER_CONFIG": str(tmp / "docker"),
                "DOCKER_LOG": str(log),
                "DEPLOY_STATUS_FILE": str(status),
                "FAKE_SERVICES": " ".join(SERVICES),
                "FAIL_ROLLOUT": "1" if fail_rollout else "",
                "KEEP_IMAGES": "1",
            }
            subprocess.run(
                ["bash", str(DEPLOY)],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            calls = log.read_text().splitlines() if log.exists() else []
            reason = status.read_text() if status.exists() else ""
            return calls, reason

    @staticmethod
    def started(calls: list[str]) -> list[str]:
        """Each service, in the order the script brings it onto the release."""
        order = []
        for call in calls:
            words = call.split()
            if words[:4] == ["compose", "up", "-d", "--no-deps"]:
                order.extend(words[4:])
            elif words[:1] == ["rollout"]:
                order.append(words[-1])
        return order

    def test_workers_restart_before_app_rolls_out(self):
        calls, _ = self.deploy()
        order = self.started(calls)
        for worker in WORKERS:
            with self.subTest(worker=worker):
                self.assertIn(worker, order)
                self.assertLess(order.index(worker), order.index("app"))

    def test_every_service_is_started_once(self):
        calls, _ = self.deploy()
        self.assertCountEqual(self.started(calls), SERVICES)

    def test_beat_and_bot_still_wait_for_the_rollout(self):
        calls, _ = self.deploy()
        order = self.started(calls)
        for service in ("beat", "bot", "redis"):
            with self.subTest(service=service):
                self.assertGreater(order.index(service), order.index("rust"))

    def test_failed_rollout_says_the_workers_are_on_the_new_release(self):
        _, reason = self.deploy(fail_rollout=True)
        self.assertIn("The new app container was not healthy", reason)
        self.assertIn("celery-campaigns", reason)

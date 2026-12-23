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

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from unittest import skipUnless

import yaml
from django.conf import settings
from django.test import SimpleTestCase

REPO = Path(settings.BASE_DIR).parent
DEPLOY = REPO / "scripts" / "deploy.sh"
WORKFLOW = REPO / ".github" / "workflows" / "deployment.yml"
PROD_COMPOSE = REPO / "docker-compose-prod.yml"


def _prod_services() -> dict:
    if not PROD_COMPOSE.exists():
        return {}
    return yaml.safe_load(PROD_COMPOSE.read_text())["services"]


def _is_worker(service: dict) -> bool:
    command = service.get("command") or ""
    if isinstance(command, list):
        command = " ".join(command)
    return " worker" in command and command.startswith("celery ")


# The real service list, so renaming or adding a worker is tested too.
SERVICES = list(_prod_services())
WORKERS = [name for name, svc in _prod_services().items() if _is_worker(svc)]

DOPPLER_PROJECTS = ("minmatar-backend", "minmatar-bot", "minmatar-frontend")

FAKE_DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$DOCKER_LOG"
case "$*" in
    "compose ps --quiet edge") echo edge-id ;;
    "compose config --services") printf '%s\\n' $FAKE_SERVICES ;;
    "compose up -d --no-deps $FAIL_WORKER") exit 1 ;;
    "compose up -d --no-deps $SLOW_WORKER")
        for _ in $(seq 100); do
            [ "$(grep -c '^done celery' "$DOCKER_LOG")" -lt "$OTHER_WORKERS" ] || break
            sleep 0.1
        done
        ;;
    "rollout "*) [ -z "$FAIL_ROLLOUT" ] || exit 1 ;;
    *"manage.py shell"*) [ -z "$FAIL_TASKS" ] || exit 1 ;;
    "image prune "*) [ -z "$FAIL_PRUNE" ] || exit 1 ;;
esac
case "$*" in "compose up -d --no-deps celery"*) echo "done $5" >> "$DOCKER_LOG" ;; esac
exit 0
"""

FAKE_SHA256SUM = "#!/usr/bin/env bash\nexit 0\n"


def _executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@skipUnless(DEPLOY.exists() and SERVICES, "scripts/ is outside the image")
@skipUnless(shutil.which("bash"), "needs bash")
class DeployOrderTests(SimpleTestCase):
    def deploy(
        self,
        fail_rollout=False,
        fail_tasks=False,
        clean_up=False,
        fail_prune=False,
        doppler_secrets=None,
        fail_worker="",
        slow_worker="",
    ) -> tuple[list[str], str]:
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
            tokens = tmp / "doppler-tokens"
            tokens.mkdir()
            if doppler_secrets is not None:
                (tmp / "bot").mkdir()
                (tmp / "frontend").mkdir()
                for project in DOPPLER_PROJECTS:
                    (tokens / f"{project}.token").write_text("dp.st.test\n")
                _executable(
                    bin_dir / "doppler",
                    "#!/usr/bin/env bash\n"
                    'echo "doppler $*" >> "$DOCKER_LOG"\n'
                    f"cat <<'JSON'\n{json.dumps(doppler_secrets)}\nJSON\n",
                )
            env = {
                **os.environ,
                "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
                "DOCKER_CONFIG": str(tmp / "docker"),
                "DOCKER_LOG": str(log),
                "DEPLOY_STATUS_FILE": str(status),
                "FAKE_SERVICES": " ".join(SERVICES),
                "FAIL_ROLLOUT": "1" if fail_rollout else "",
                "FAIL_WORKER": fail_worker or "none",
                "SLOW_WORKER": slow_worker or "none",
                "OTHER_WORKERS": str(len(WORKERS) - 1),
                "FAIL_TASKS": "1" if fail_tasks else "",
                "FAIL_PRUNE": "1" if fail_prune else "",
                "KEEP_IMAGES": "" if clean_up else "1",
                "DOPPLER_TOKEN_DIR": str(tokens),
                "PROXY_SETTLE_SECONDS": "0",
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

    def test_prod_compose_has_workers(self):
        self.assertIn("celery-campaigns", WORKERS)
        self.assertNotIn("beat", WORKERS)

    def test_workers_restart_before_app_rolls_out(self):
        calls, _ = self.deploy()
        order = self.started(calls)
        for worker in WORKERS:
            with self.subTest(worker=worker):
                self.assertIn(worker, order)
                self.assertLess(order.index(worker), order.index("app"))

    def test_a_slow_worker_does_not_hold_up_the_others(self):
        """On 2026-12-23 one worker took a minute to stop, and in a single
        `compose up` no other worker started until it had."""
        calls, reason = self.deploy(slow_worker="celery-eveonline")
        self.assertEqual(reason, "")
        done = [c.split()[1] for c in calls if c.startswith("done ")]
        self.assertCountEqual(done, WORKERS)
        self.assertEqual(done[-1], "celery-eveonline")

    def test_app_waits_for_the_slowest_worker(self):
        calls, _ = self.deploy(slow_worker="celery-eveonline")
        app = next(i for i, c in enumerate(calls) if c.startswith("rollout "))
        self.assertLess(calls.index("done celery-eveonline"), app)

    def test_a_worker_that_does_not_restart_stops_the_deploy(self):
        calls, reason = self.deploy(fail_worker="celery-campaigns")
        self.assertNotIn("app", self.started(calls))
        self.assertIn("workers did not all restart", reason)
        released = reason.split("Already on the new release: ")[1]
        self.assertIn("celery-eveonline", released)
        self.assertNotIn("celery-campaigns", released)

    def test_every_service_is_started_once(self):
        calls, _ = self.deploy()
        self.assertCountEqual(self.started(calls), SERVICES)

    def test_docker_proxy_is_up_before_edge_restarts(self):
        # edge reads the Docker API only through docker-proxy: started after
        # it, edge would route nothing until the end of the deploy.
        calls, _ = self.deploy()
        order = self.started(calls)
        self.assertLess(order.index("docker-proxy"), order.index("edge"))
        self.assertLess(order.index("edge"), order.index("app"))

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

    def test_tasks_load_before_any_worker_restarts(self):
        calls, _ = self.deploy()
        task_check = next(
            i for i, c in enumerate(calls) if "manage.py shell" in c
        )
        first_up = next(
            i
            for i, c in enumerate(calls)
            if c.startswith("compose up -d --no-deps celery")
        )
        self.assertLess(task_check, first_up)

    def test_tasks_that_dont_load_stop_the_deploy(self):
        calls, reason = self.deploy(fail_tasks=True)
        self.assertEqual(self.started(calls), [])
        self.assertIn("Celery tasks did not load", reason)
        self.assertIn("Nothing was replaced", reason)

    def test_env_files_come_from_doppler_before_the_build(self):
        calls, _ = self.deploy(doppler_secrets={"SECRET_KEY": "abc"})
        downloads = [
            i for i, c in enumerate(calls) if c.startswith("doppler ")
        ]
        build = calls.index("compose build")
        self.assertEqual(len(downloads), len(DOPPLER_PROJECTS))
        self.assertLess(max(downloads), build)

    def test_a_value_doppler_cant_write_stops_the_deploy(self):
        calls, reason = self.deploy(doppler_secrets={"SECRET_KEY": "a$b"})
        self.assertNotIn("compose build", calls)
        self.assertEqual(self.started(calls), [])
        self.assertIn("can't be written to an env file", reason)
        self.assertIn("Nothing was changed", reason)

    def test_no_tokens_deploys_with_the_files_on_disk(self):
        calls, reason = self.deploy()
        self.assertIn("compose build", calls)
        self.assertEqual(reason, "")

    @skipUnless(WORKFLOW.exists(), ".github/ is outside the image")
    def test_failed_cleanup_is_not_announced_as_a_failed_release(self):
        """The workflow picks the notice by how deploy.sh's reason starts."""
        notify = _workflow_jobs()["notify-discord-failure"]["steps"][0]
        live_prefix = re.search(
            r"startsWith\(needs\.build\.outputs\.reason, '([^']+)'\)",
            notify["with"]["args"],
        )
        self.assertIsNotNone(live_prefix)
        _, cleanup = self.deploy(clean_up=True, fail_prune=True)
        _, rollout = self.deploy(fail_rollout=True)
        live = f"DEPLOY_REASON: {live_prefix.group(1)}"
        self.assertTrue(cleanup.startswith(live), cleanup)
        self.assertTrue(rollout.startswith("DEPLOY_REASON: "), rollout)
        self.assertFalse(rollout.startswith(live), rollout)

    def test_cleanup_caps_the_build_cache_after_the_release(self):
        """A week of cache alone outgrew the disk in a busy week."""
        calls, reason = self.deploy(clean_up=True)
        self.assertEqual(reason, "")
        cap = calls.index("builder prune -f --keep-storage 60GB")
        last_start = max(
            i
            for i, c in enumerate(calls)
            if c.startswith(("compose up", "rollout "))
        )
        self.assertGreater(cap, last_start)


def _workflow_jobs() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]


@skipUnless(WORKFLOW.exists(), ".github/ is outside the image")
class DeployTimeLimitTests(SimpleTestCase):
    def test_deploy_may_run_longer_than_the_action_default(self):
        """The action's 10 minute default cut off a deploy on 2026-12-21."""
        deploy = next(
            step["with"]
            for step in _workflow_jobs()["build"]["steps"]
            if step.get("with", {}).get("script") == "deploy"
        )
        limit = re.fullmatch(r"(\d+)m", deploy.get("command_timeout", "10m"))
        self.assertIsNotNone(limit)
        self.assertGreaterEqual(int(limit.group(1)), 20)

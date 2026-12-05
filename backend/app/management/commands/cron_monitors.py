"""List Sentry cron monitors that beat no longer checks in for, and retire them.

Beat stops sending check-ins when a schedule leaves
``app.monitoring.monitored_schedules`` (for example after a
``CHARACTER_SYNC_MODE`` switch), but the monitor Sentry created stays active
and reports a missed check-in on every tick. See
docs/architecture/celery-queues.md#cron-monitors.
"""

from __future__ import annotations

import os

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from app.monitoring import CHARACTER_SYNC_MONITORS, classify_cron_monitors

DEFAULT_API_URL = "https://sentry.io/api/0"
DEFAULT_ORG = "minmatar-fleet"
TIMEOUT_SECONDS = 30


class SentryCrons:
    """The few Sentry cron-monitor endpoints this command needs."""

    def __init__(self, token: str, org: str, api_url: str = DEFAULT_API_URL):
        self.org = org
        self.api_url = api_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {token}"

    def monitors(self) -> list[dict]:
        url = f"{self.api_url}/organizations/{self.org}/monitors/"
        found = []
        while url:
            response = self.session.get(url, timeout=TIMEOUT_SECONDS)
            response.raise_for_status()
            found.extend(response.json())
            following = response.links.get("next") or {}
            url = (
                following.get("url")
                if following.get("results") == "true"
                else None
            )
        return found

    def _monitor_url(self, monitor: dict) -> str:
        project = (monitor.get("project") or {}).get("slug")
        if not project:
            raise CommandError(f"Monitor {monitor['slug']} has no project")
        return (
            f"{self.api_url}/projects/{self.org}/{project}/monitors/"
            f"{monitor['slug']}/"
        )

    def disable(self, monitor: dict) -> None:
        response = self.session.put(
            self._monitor_url(monitor),
            json={"status": "disabled"},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()

    def delete(self, monitor: dict) -> None:
        response = self.session.delete(
            self._monitor_url(monitor), timeout=TIMEOUT_SECONDS
        )
        response.raise_for_status()


class Command(BaseCommand):
    help = (
        "List Sentry cron monitors for beat schedules that no longer send "
        "check-ins (they report a missed check-in every tick), and disable "
        "or delete them. Needs SENTRY_AUTH_TOKEN."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--mode",
            choices=sorted(CHARACTER_SYNC_MONITORS),
            help="CHARACTER_SYNC_MODE to check against (default: this host's)",
        )
        parser.add_argument(
            "--project",
            default=os.environ.get("SENTRY_CELERY_PROJECT", ""),
            help="Only monitors in this Sentry project slug "
            "(default: SENTRY_CELERY_PROJECT, else every project)",
        )
        action = parser.add_mutually_exclusive_group()
        action.add_argument(
            "--disable",
            action="store_true",
            help="Disable the orphaned monitors (reversible in Sentry)",
        )
        action.add_argument(
            "--delete",
            action="store_true",
            help="Delete the orphaned monitors and their check-in history",
        )

    def handle(self, *args, **options):
        token = os.environ.get("SENTRY_AUTH_TOKEN", "")
        if not token:
            raise CommandError(
                "Set SENTRY_AUTH_TOKEN to a Sentry token with org:read, "
                "project:read and project:write"
            )
        mode = options["mode"] or os.environ.get(
            "CHARACTER_SYNC_MODE", "fanout"
        )
        if mode not in CHARACTER_SYNC_MONITORS:
            raise CommandError(
                f"Unknown CHARACTER_SYNC_MODE {mode!r}: pass --mode"
            )
        client = SentryCrons(
            token,
            org=os.environ.get("SENTRY_ORG", DEFAULT_ORG),
            api_url=os.environ.get("SENTRY_API_URL", DEFAULT_API_URL),
        )
        try:
            monitors = client.monitors()
        except requests.RequestException as exc:
            raise CommandError(f"Could not list monitors: {exc}") from exc
        project = options["project"]
        if project:
            monitors = [
                monitor
                for monitor in monitors
                if (monitor.get("project") or {}).get("slug") == project
            ]
        groups = classify_cron_monitors(
            monitors, settings.CELERYBEAT_SCHEDULE.keys(), mode
        )
        self.stdout.write(
            f"CHARACTER_SYNC_MODE={mode}; project: {project or 'every project'}"
        )
        self._report(groups)
        orphaned = [
            monitor
            for monitor, _ in groups["orphaned"]
            if options["delete"] or monitor.get("status") != "disabled"
        ]
        if not (options["disable"] or options["delete"]):
            if orphaned:
                self.stdout.write(
                    "Dry run: pass --disable or --delete to retire "
                    f"{len(orphaned)} orphaned monitor(s)."
                )
            return
        verb = "Deleted" if options["delete"] else "Disabled"
        for monitor in orphaned:
            try:
                if options["delete"]:
                    client.delete(monitor)
                else:
                    client.disable(monitor)
            except requests.RequestException as exc:
                raise CommandError(
                    f"Could not change {monitor['slug']}: {exc}"
                ) from exc
            self.stdout.write(f"{verb} {monitor['slug']}")
        self.stdout.write(f"{verb} {len(orphaned)} orphaned monitor(s).")

    def _report(self, groups):
        titles = {
            "monitored": "Monitored (beat checks in)",
            "orphaned": "Orphaned (beat no longer checks in)",
            "unknown": "No matching beat schedule (left alone)",
        }
        for key, title in titles.items():
            self.stdout.write(f"{title}: {len(groups[key])}")
            for monitor, schedule in groups[key]:
                status = monitor.get("status", "?")
                line = f"  {monitor.get('slug')} [{status}]"
                if schedule and schedule != monitor.get("name"):
                    line += f" <- {schedule}"
                self.stdout.write(line)

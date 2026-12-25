import os
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase
from sentry_sdk.utils import match_regex_list

from app import monitoring
from app.management.commands.cron_monitors import SentryCrons
from app.monitoring import (
    CRON_MONITORED_SCHEDULES,
    detect_component,
    dsn_for,
    tick_task_names,
    traces_sampler,
    monitored_schedules,
    unmonitored_schedules_pattern,
)
from app.monitoring import scrub_query_string
from app.monitoring import before_send, before_send_transaction


class ComponentTestCase(SimpleTestCase):
    def test_detects_the_process(self):
        self.assertEqual(
            detect_component(["celery", "-A", "app", "beat", "-l", "info"]),
            "beat",
        )
        self.assertEqual(
            detect_component(["celery", "-A", "app", "worker", "-Q", "feed"]),
            "worker",
        )
        self.assertEqual(detect_component(["gunicorn", "app.wsgi"]), "web")

    def test_celery_processes_share_the_celery_project(self):
        env = {"SENTRY_BACKEND_DSN": "backend", "SENTRY_CELERY_DSN": "celery"}
        with patch.dict(os.environ, env):
            self.assertEqual(dsn_for("web"), "backend")
            self.assertEqual(dsn_for("beat"), "celery")
            self.assertEqual(dsn_for("worker"), "celery")
        with patch.dict(os.environ, {"SENTRY_BACKEND_DSN": "backend"}):
            os.environ.pop("SENTRY_CELERY_DSN", None)
            self.assertEqual(dsn_for("worker"), "backend")


class SamplingTestCase(SimpleTestCase):
    def test_ticks_are_sampled_lightly(self):
        self.assertIn("feed.tasks.poll_zkill_r2z2", tick_task_names())
        self.assertIn("app.tasks.monitor_queue_health", tick_task_names())
        self.assertNotIn(
            "market.tasks.fetch_eve_market_contracts", tick_task_names()
        )
        tick = {"celery_job": {"task": "feed.tasks.poll_zkill_r2z2"}}
        other = {
            "celery_job": {"task": "market.tasks.fetch_eve_market_contracts"}
        }
        self.assertEqual(traces_sampler(tick), 0.02)
        self.assertEqual(traces_sampler(other), 0.2)
        self.assertEqual(traces_sampler({"wsgi_environ": {}}), 0.2)

    def test_follows_the_parent_decision(self):
        self.assertEqual(traces_sampler({"parent_sampled": True}), 1.0)
        self.assertEqual(traces_sampler({"parent_sampled": False}), 0.0)

    def test_rates_come_from_the_environment(self):
        with patch.dict(
            os.environ,
            {
                "SENTRY_TRACES_SAMPLE_RATE": "0.5",
                "SENTRY_TICK_TRACES_SAMPLE_RATE": "0",
            },
        ):
            self.assertEqual(traces_sampler({}), 0.5)
            self.assertEqual(
                traces_sampler(
                    {"celery_job": {"task": "feed.tasks.poll_zkill_r2z2"}}
                ),
                0.0,
            )


class CronMonitorTestCase(SimpleTestCase):
    def test_only_listed_schedules_are_monitored(self):
        excluded = [unmonitored_schedules_pattern()]
        for name in CRON_MONITORED_SCHEDULES:
            with self.subTest(name):
                self.assertFalse(match_regex_list(name, excluded))
        for name in ("[Misc] Check Fleets", "[Feed] Poll zKill R2Z2"):
            with self.subTest(name):
                self.assertTrue(match_regex_list(name, excluded))

    def test_character_monitor_follows_the_sync_mode(self):
        fanout = monitoring.CHARACTER_FANOUT_SCHEDULE
        scheduler = monitoring.CHARACTER_SCHEDULER_SCHEDULE
        cases = {
            "fanout": {fanout},
            "shadow": {fanout, scheduler},
            "scheduled": {scheduler},
            "typo": {fanout},
        }
        for mode, expected in cases.items():
            with self.subTest(mode):
                names = set(monitored_schedules(mode))
                self.assertEqual(expected, names & {fanout, scheduler})
                self.assertTrue(set(CRON_MONITORED_SCHEDULES) <= names)
                excluded = [unmonitored_schedules_pattern(mode)]
                for name in (fanout, scheduler):
                    self.assertEqual(
                        name not in expected,
                        bool(match_regex_list(name, excluded)),
                    )

    def test_mode_comes_from_the_environment(self):
        with patch.dict("os.environ", {"CHARACTER_SYNC_MODE": "scheduled"}):
            self.assertIn(
                monitoring.CHARACTER_SCHEDULER_SCHEDULE, monitored_schedules()
            )
            self.assertNotIn(
                monitoring.CHARACTER_FANOUT_SCHEDULE, monitored_schedules()
            )


class TaskSignalsTestCase(SimpleTestCase):
    def test_tags_the_queue(self):
        with patch("app.monitoring.sentry_sdk.set_tag") as set_tag:
            monitoring.tag_task_run(
                SimpleNamespace(delivery_info={"routing_key": "market"})
            )
            monitoring.tag_task_run(SimpleNamespace(delivery_info=None))
        set_tag.assert_called_once_with("celery.queue", "market")

    def test_metrics_never_raise(self):
        with patch(
            "app.monitoring.sentry_sdk.metrics.count", side_effect=RuntimeError
        ):
            monitoring.record_task_skip("t", "cooldown")
        with patch(
            "app.monitoring.sentry_sdk.metrics.gauge", side_effect=RuntimeError
        ):
            monitoring.gauge("g", 1, queue="celery")


def _monitor(name, slug=None, status="active"):
    return {
        "name": name,
        "slug": slug or monitoring.monitor_slug(name),
        "status": status,
        "project": {"slug": "celery"},
    }


class OrphanedCronMonitorTestCase(SimpleTestCase):
    """Monitors beat stopped checking in for (MINMATAR-CELERY-P3)."""

    def test_slug_matches_sentry(self):
        self.assertEqual(
            monitoring.monitor_slug(monitoring.CHARACTER_SCHEDULER_SCHEDULE),
            "characters-queue-due-character-syncs",
        )

    def test_matches_name_slug_and_shortened_slug(self):
        names = settings.CELERYBEAT_SCHEDULE.keys()
        fanout = monitoring.CHARACTER_FANOUT_SCHEDULE
        cases = (
            ({"name": fanout, "slug": "x"}, fanout),
            (
                {
                    "name": "characters-queue-due-character-syncs",
                    "slug": "characters-queue-due-character-syncs",
                },
                monitoring.CHARACTER_SCHEDULER_SCHEDULE,
            ),
            (
                {
                    "name": "?",
                    "slug": "characters-update-characters-assets-skills-ki",
                },
                fanout,
            ),
            ({"name": "?", "slug": "characters"}, None),
            ({"name": "?", "slug": ""}, None),
            ({"name": "?", "slug": "not-a-schedule-of-ours-at-all"}, None),
        )
        for monitor, expected in cases:
            with self.subTest(monitor["slug"]):
                self.assertEqual(
                    expected, monitoring.cron_monitor_schedule(monitor, names)
                )

    def test_fanout_orphans_the_scheduler_monitor(self):
        monitors = [
            _monitor(monitoring.CHARACTER_SCHEDULER_SCHEDULE),
            _monitor(monitoring.CHARACTER_FANOUT_SCHEDULE),
            _monitor("[Queues] Monitor queue health"),
            _monitor("[Misc] Check Fleets"),
            _monitor("[Gone] Removed long ago"),
        ]
        names = settings.CELERYBEAT_SCHEDULE.keys()
        groups = monitoring.classify_cron_monitors(monitors, names, "fanout")
        slugs = {
            key: {monitor["slug"] for monitor, _ in value}
            for key, value in groups.items()
        }
        self.assertEqual(
            {"characters-queue-due-character-syncs", "misc-check-fleets"},
            slugs["orphaned"],
        )
        self.assertEqual({"gone-removed-long-ago"}, slugs["unknown"])
        self.assertIn(
            monitoring.monitor_slug(monitoring.CHARACTER_FANOUT_SCHEDULE),
            slugs["monitored"],
        )
        scheduled = monitoring.classify_cron_monitors(
            monitors, names, "scheduled"
        )
        self.assertIn(
            monitoring.CHARACTER_FANOUT_SCHEDULE,
            {schedule for _, schedule in scheduled["orphaned"]},
        )

    def test_every_monitored_schedule_is_a_beat_entry(self):
        for mode in monitoring.CHARACTER_SYNC_MONITORS:
            for name in monitored_schedules(mode):
                with self.subTest(name):
                    self.assertIn(name, settings.CELERYBEAT_SCHEDULE)


class CronMonitorsCommandTestCase(SimpleTestCase):
    monitors = (
        _monitor(monitoring.CHARACTER_SCHEDULER_SCHEDULE),
        _monitor(monitoring.CHARACTER_FANOUT_SCHEDULE),
        _monitor("[Misc] Check Fleets", status="disabled"),
    )

    def _run(self, *args, mode="fanout"):
        out = StringIO()
        env = {"SENTRY_AUTH_TOKEN": "token", "CHARACTER_SYNC_MODE": mode}
        with patch.dict(os.environ, env), patch(
            "app.management.commands.cron_monitors.SentryCrons"
        ) as crons:
            crons.return_value.monitors.return_value = list(self.monitors)
            call_command("cron_monitors", *args, stdout=out)
        return out.getvalue(), crons.return_value

    def test_dry_run_changes_nothing(self):
        output, client = self._run()
        self.assertIn("characters-queue-due-character-syncs [active]", output)
        self.assertIn("Dry run", output)
        client.disable.assert_not_called()
        client.delete.assert_not_called()

    def test_disables_only_active_orphans(self):
        output, client = self._run("--disable")
        disabled = [c.args[0]["slug"] for c in client.disable.call_args_list]
        self.assertEqual(["characters-queue-due-character-syncs"], disabled)
        self.assertIn("Disabled 1 orphaned monitor(s).", output)

    def test_delete_includes_disabled_orphans(self):
        _, client = self._run("--delete")
        deleted = {c.args[0]["slug"] for c in client.delete.call_args_list}
        self.assertEqual(
            {"characters-queue-due-character-syncs", "misc-check-fleets"},
            deleted,
        )

    def test_scheduled_mode_keeps_the_scheduler_monitor(self):
        output, client = self._run("--disable", mode="scheduled")
        self.assertIn("CHARACTER_SYNC_MODE=scheduled", output)
        disabled = [c.args[0]["slug"] for c in client.disable.call_args_list]
        self.assertEqual(
            [monitoring.monitor_slug(monitoring.CHARACTER_FANOUT_SCHEDULE)],
            disabled,
        )

    def test_unknown_mode_is_refused(self):
        # An unknown mode would count as fanout and retire the live
        # scheduler monitor on a scheduled host.
        with self.assertRaises(CommandError):
            self._run("--disable", mode="schedueld")
        with self.assertRaises(CommandError):
            self._run("--disable", "--mode", "schedueld")

    def test_project_limits_the_monitors(self):
        output, client = self._run("--disable", "--project", "other")
        client.disable.assert_not_called()
        self.assertIn("project: other", output)
        self.assertIn("Orphaned (beat no longer checks in): 0", output)

    def test_needs_a_token(self):
        with patch.dict(os.environ, {"SENTRY_AUTH_TOKEN": ""}):
            with self.assertRaises(CommandError):
                call_command("cron_monitors", stdout=StringIO())


class SentryCronsClientTestCase(SimpleTestCase):
    def test_pages_and_targets_the_project_endpoint(self):
        client = SentryCrons("token", org="org", api_url="https://s/api/0/")
        first = SimpleNamespace(
            json=lambda: [{"slug": "a"}],
            links={"next": {"url": "https://s/next", "results": "true"}},
            raise_for_status=lambda: None,
        )
        last = SimpleNamespace(
            json=lambda: [{"slug": "b"}],
            links={"next": {"url": "https://s/end", "results": "false"}},
            raise_for_status=lambda: None,
        )
        with patch.object(
            client.session, "get", side_effect=[first, last]
        ) as get:
            slugs = [monitor["slug"] for monitor in client.monitors()]
        self.assertEqual(["a", "b"], slugs)
        self.assertEqual(
            "https://s/api/0/organizations/org/monitors/",
            get.call_args_list[0].args[0],
        )
        with patch.object(client.session, "put") as put:
            client.disable({"slug": "a", "project": {"slug": "celery"}})
        self.assertEqual(
            "https://s/api/0/projects/org/celery/monitors/a/",
            put.call_args.args[0],
        )
        self.assertEqual({"status": "disabled"}, put.call_args.kwargs["json"])


class SentryScrubTests(SimpleTestCase):
    def test_sign_in_parameters_are_filtered_from_the_request(self):

        event = {
            "request": {
                "url": "https://api.example/oauth2/login/redirect?code=SECRET&state=S1&next=%2Fadmin",
                "query_string": "code=SECRET&token=T&keep=1",
            }
        }
        out = before_send(event, {})
        blob = str(out)
        for secret in ("SECRET", "S1", "=T&"):
            self.assertNotIn(secret, blob)
        self.assertIn("keep=1", out["request"]["query_string"])
        self.assertIn("next=", out["request"]["url"])

    def test_list_and_dict_query_strings_are_filtered(self):

        self.assertEqual(
            scrub_query_string([["refresh_token", "R"], ["a", "b"]]),
            [["refresh_token", "[Filtered]"], ["a", "b"]],
        )
        self.assertEqual(
            scrub_query_string({"code_verifier": "V", "a": "b"}),
            {"code_verifier": "[Filtered]", "a": "b"},
        )


class EnvIntTestCase(SimpleTestCase):
    def test_reads_a_number_and_falls_back_on_junk(self):
        # pylint: disable=protected-access
        with patch.dict(os.environ, {"SENTRY_MAX_VALUE_LENGTH": "8192"}):
            self.assertEqual(
                monitoring._env_int("SENTRY_MAX_VALUE_LENGTH", 4096), 8192
            )
        with patch.dict(os.environ, {"SENTRY_MAX_VALUE_LENGTH": "lots"}):
            self.assertEqual(
                monitoring._env_int("SENTRY_MAX_VALUE_LENGTH", 4096), 4096
            )
        with patch.dict(os.environ, {"SENTRY_MAX_VALUE_LENGTH": "0"}):
            self.assertEqual(
                monitoring._env_int("SENTRY_MAX_VALUE_LENGTH", 4096), 4096
            )
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SENTRY_MAX_VALUE_LENGTH", None)
            self.assertEqual(
                monitoring._env_int("SENTRY_MAX_VALUE_LENGTH", 4096), 4096
            )


class WhereaboutsTests(SimpleTestCase):
    """Which pilot has which ship where stays out of Sentry."""

    @staticmethod
    def event(url, module):
        return {
            "request": {"url": url, "data": {"pilots": [1]}},
            "exception": {
                "values": [
                    {
                        "stacktrace": {
                            "frames": [
                                {"module": module, "vars": {"pile": "x"}},
                                {"module": "django.db", "vars": {"sql": "x"}},
                            ]
                        }
                    },
                    {"stacktrace": None},
                ]
            },
        }

    def frames(self, event):
        return event["exception"]["values"][0]["stacktrace"]["frames"]

    def test_errors_in_the_assets_pages_keep_no_variables(self):
        for url, module in (
            ("https://api/api/idle-assets/alliance/asks", "django.core"),
            ("https://api/api/notifications/", "idle_assets.helpers.asks"),
        ):
            event = before_send(self.event(url, module), {})
            self.assertNotIn("data", event["request"])
            for frame in self.frames(event):
                self.assertNotIn("vars", frame)

    def test_neither_errors_nor_traces_keep_what_was_searched(self):
        url = "https://api/api/idle-assets/alliance/overview"
        for keep in (before_send, before_send_transaction):
            event = self.event(f"{url}?find=Mira", "django.core")
            event["request"]["query_string"] = "find=Mira&key=77"
            request = keep(event, {})["request"]
            self.assertEqual(url, request["url"])
            self.assertNotIn("query_string", request)

    def test_other_errors_keep_theirs(self):
        event = before_send(
            self.event("https://api/api/fleets/", "fleets.models"), {}
        )
        self.assertIn("data", event["request"])
        self.assertIn("vars", self.frames(event)[0])

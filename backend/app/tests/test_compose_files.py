"""
The compose files must parse the way docker compose reads them.

An unquoted list entry containing ": " (``- KEY=Help: url``) is a YAML map,
not a string, and ``docker compose`` then refuses the whole file. On the
production host that fails the deploy at the image build step.
"""

from pathlib import Path
from unittest import skipUnless

import yaml
from django.conf import settings
from django.test import SimpleTestCase

REPO = Path(settings.BASE_DIR).parent
COMPOSE_FILES = sorted(REPO.glob("docker-compose*.yml"))

# Service keys whose list form must hold only strings.
STRING_LIST_KEYS = (
    "environment",
    "labels",
    "ports",
    "volumes",
    "extra_hosts",
    "env_file",
    "command",
    "entrypoint",
)


def non_string_entries(compose: dict):
    for name, service in (compose.get("services") or {}).items():
        for key in STRING_LIST_KEYS:
            value = service.get(key)
            if isinstance(value, list):
                for index, entry in enumerate(value):
                    if not isinstance(entry, (str, int)):
                        yield f"services.{name}.{key}[{index}]: {entry!r}"
        build = service.get("build")
        args = build.get("args") if isinstance(build, dict) else None
        if isinstance(args, list):
            for index, entry in enumerate(args):
                if not isinstance(entry, str):
                    yield f"services.{name}.build.args[{index}]: {entry!r}"


class ComposeFilesTestCase(SimpleTestCase):
    @skipUnless(COMPOSE_FILES, "compose files are outside the image")
    def test_list_entries_are_strings(self):
        for path in COMPOSE_FILES:
            with self.subTest(file=path.name):
                compose = yaml.safe_load(path.read_text())
                problems = list(non_string_entries(compose))
                self.assertEqual(
                    problems,
                    [],
                    f"{path.name}: quote these entries (an unquoted "
                    "': ' makes YAML read them as maps)",
                )


class VoiceAuthRestartTestCase(SimpleTestCase):
    """voice-auth must come back on its own when its main loop hangs.

    Docker never restarts a container that is only unhealthy. voice-auth's
    watchdog exits the process instead (voice/voice_auth/health.py), which
    needs ``restart: always``; the healthcheck still flags it meanwhile.
    """

    @skipUnless(
        (REPO / "docker-compose-prod.yml").exists(),
        "compose files are outside the image",
    )
    def test_voice_auth_restarts_and_has_a_healthcheck_with_retries(self):
        compose = yaml.safe_load(
            (REPO / "docker-compose-prod.yml").read_text()
        )
        service = compose["services"]["voice-auth"]
        self.assertEqual(service.get("restart"), "always")
        healthcheck = service.get("healthcheck") or {}
        self.assertIn("/health", " ".join(healthcheck.get("test") or []))
        self.assertGreaterEqual(int(healthcheck.get("retries", 0)), 2)


class CertificateMountTestCase(SimpleTestCase):
    """No container reads every site's private key.

    ``/etc/letsencrypt`` holds them all, so a service mounts only its own
    certificate: the ``live/`` folder and the ``archive/`` one it links to.
    """

    @skipUnless(
        (REPO / "docker-compose-prod.yml").exists(),
        "compose files are outside the image",
    )
    def test_only_the_voice_certificate_is_mounted_read_only(self):
        compose = yaml.safe_load(
            (REPO / "docker-compose-prod.yml").read_text()
        )
        mounts = {
            (name, str(volume))
            for name, service in compose["services"].items()
            for volume in service.get("volumes") or []
            if "letsencrypt" in str(volume)
        }
        folders = [
            f"/etc/letsencrypt/{part}/voice.minmatar.org"
            for part in ("live", "archive")
        ]
        self.assertEqual(
            mounts,
            {("voice-auth", f"{path}:{path}:ro") for path in folders},
        )
        environment = compose["services"]["voice-auth"]["environment"]
        for key, file in (
            ("VOICE_CERT_FILE", "fullchain.pem"),
            ("VOICE_KEY_FILE", "privkey.pem"),
        ):
            self.assertIn(f"{key}={folders[0]}/{file}", environment)


class BackendSdeMountTestCase(SimpleTestCase):
    """The backend must see the host's SDE snapshot.

    Campaign areas expand into systems from it (campaigns/services/areas.py,
    which looks in ``BASE_DIR.parent / frontend/app/src/data``). Without the
    mount an area matches no systems, and nothing says so.
    """

    @skipUnless(
        (REPO / "docker-compose-prod.yml").exists(),
        "compose files are outside the image",
    )
    def test_app_and_celery_workers_mount_the_sde_read_only(self):
        compose = yaml.safe_load(
            (REPO / "docker-compose-prod.yml").read_text()
        )
        # The image's BASE_DIR is /opt/minmatar.
        wanted = "./frontend/app/src/data:/opt/frontend/app/src/data:ro"
        backend = [
            name
            for name in compose["services"]
            if name == "app" or name.startswith("celery")
        ]
        self.assertIn("celery-feed", backend)
        self.assertIn("celery-campaigns", backend)
        for name in backend:
            with self.subTest(service=name):
                volumes = compose["services"][name].get("volumes") or []
                self.assertIn(wanted, volumes)


class WorkerStopGraceTestCase(SimpleTestCase):
    """A worker killed while it holds messages strands them in Redis for an
    hour (the visibility timeout); one that has time to exit hands them back.
    """

    @skipUnless(
        (REPO / "docker-compose-prod.yml").exists(),
        "compose files are outside the image",
    )
    def test_celery_workers_get_three_minutes_to_stop(self):
        compose = yaml.safe_load(
            (REPO / "docker-compose-prod.yml").read_text()
        )
        workers = {
            name: service
            for name, service in compose["services"].items()
            if " worker " in str(service.get("command"))
        }
        self.assertIn("celery-eveonline", workers)
        for name, service in workers.items():
            with self.subTest(service=name):
                self.assertEqual(service.get("stop_grace_period"), "180s")


class MetabaseSecretsTestCase(SimpleTestCase):
    """Metabase is a third-party app on the internet: it gets its own MB_
    settings only, never the backend's .env (SECRET_KEY signs every pilot's
    sign-in token)."""

    @skipUnless(
        (REPO / "docker-compose-prod.yml").exists(),
        "compose files are outside the image",
    )
    def test_metabase_gets_only_its_own_settings(self):
        compose = yaml.safe_load(
            (REPO / "docker-compose-prod.yml").read_text()
        )
        service = compose["services"]["metabase"]
        self.assertNotIn("env_file", service)
        environment = service.get("environment") or {}
        self.assertIn("MB_DB_HOST", environment)
        for name in environment:
            with self.subTest(name=name):
                self.assertTrue(name.startswith("MB_"), name)


class RedisPasswordTestCase(SimpleTestCase):
    """Redis holds the Celery queues, the cache and the voice sign-in
    records: only clients with its password may use it."""

    @skipUnless(
        (REPO / "docker-compose-prod.yml").exists(),
        "compose files are outside the image",
    )
    def test_redis_requires_its_password_and_voice_auth_sends_it(self):
        compose = yaml.safe_load(
            (REPO / "docker-compose-prod.yml").read_text()
        )
        services = compose["services"]
        command = services["redis"]["command"]
        self.assertIn("--requirepass", command)
        self.assertEqual(
            command[command.index("--requirepass") + 1],
            "${REDIS_PASSWORD:?}",
        )
        voice = services["voice-auth"]["environment"]
        self.assertIn("VOICE_REDIS_URL=${VOICE_REDIS_URL:?}", voice)
        for name, service in services.items():
            for entry in service.get("environment") or []:
                with self.subTest(service=name, entry=entry):
                    self.assertNotIn("redis://redis", str(entry))


class NonRootImagesTestCase(SimpleTestCase):
    """The backend (app, Celery workers, beat) and bot images run as their own
    user, not root, and no compose service switches them back."""

    DOCKERFILES = {"backend": "minmatar", "bot": "bot"}

    def test_backend_and_bot_images_run_as_their_own_user(self):
        for folder, user in self.DOCKERFILES.items():
            lines = (REPO / folder / "Dockerfile").read_text().splitlines()
            users = [
                line.split()[1] for line in lines if line.startswith("USER ")
            ]
            self.assertEqual(users[-1:], [user], f"{folder}/Dockerfile")
            self.assertIn(f"chown -R {user}:{user}", "\n".join(lines))

    def test_no_compose_service_runs_them_as_root(self):
        for path in COMPOSE_FILES:
            compose = yaml.safe_load(path.read_text())
            for name, service in (compose.get("services") or {}).items():
                self.assertNotIn(
                    str(service.get("user", "")).split(":", maxsplit=1)[0],
                    ("root", "0"),
                    f"{path.name}: services.{name}",
                )


class DockerSocketProxyTestCase(SimpleTestCase):
    """Traefik (edge) reads the Docker API through a read-only proxy; only the
    proxy mounts the Docker socket."""

    def setUp(self):
        path = REPO / "docker-compose-prod.yml"
        self.compose = yaml.safe_load(path.read_text())
        self.services = self.compose["services"]

    def test_only_the_proxy_mounts_the_docker_socket(self):
        mounting = [
            name
            for name, service in self.services.items()
            if any(
                "docker.sock" in str(v) for v in service.get("volumes") or []
            )
        ]
        self.assertEqual(mounting, ["docker-proxy"])

    def test_edge_reads_docker_through_the_proxy(self):
        edge = self.services["edge"]
        self.assertIn(
            "--providers.docker.endpoint=tcp://docker-proxy:2375",
            edge["command"],
        )
        self.assertIn("docker_api", edge["networks"])

    def test_the_proxy_only_reads_and_stays_internal(self):
        proxy = self.services["docker-proxy"]
        env = dict(entry.split("=", 1) for entry in proxy["environment"])
        self.assertEqual(env.get("POST"), "0")
        for grant in (
            "EXEC",
            "IMAGES",
            "NETWORKS",
            "VOLUMES",
            "BUILD",
            "SECRETS",
        ):
            self.assertNotEqual(env.get(grant), "1", grant)
        self.assertEqual(proxy["networks"], ["docker_api"])
        self.assertTrue(self.compose["networks"]["docker_api"]["internal"])
        self.assertNotIn("ports", proxy)
        on_api = [
            name
            for name, service in self.services.items()
            if "docker_api" in (service.get("networks") or [])
        ]
        self.assertEqual(sorted(on_api), ["docker-proxy", "edge"])

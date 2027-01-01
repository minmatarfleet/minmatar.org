"""
Environment-driven settings shared by every settings module.

``settings.py.example`` (the file the Dockerfile deploys as settings.py)
and ``settings_test.py`` both do ``from app.settings_env import *`` and
then add only what differs: secrets, databases, caches, CORS and test
overrides. Add a new env-driven setting here once instead of in each
settings file.

This module must stay free of side effects (no sentry init, no network).
"""

import os
from pathlib import Path

from app.allowed_hosts import parse_allowed_hosts

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


def env_int(name, default):
    """Read an int from the environment.

    Falls back to the default when the variable is unset *or* blank.
    A freshly copied .env.example leaves the Discord IDs below empty
    until you create your own Discord app, and a bare int("") would
    crash Django on startup.
    """
    value = os.environ.get(name, "").strip()
    return int(value) if value else default


def env_str(name, default=""):
    """Read a string from the environment; blank counts as unset."""
    value = os.environ.get(name, "").strip()
    return value if value else default


_TRUE_VALUES = {"1", "true", "yes", "on"}


def env_bool(name, default=False):
    """Read a boolean from the environment.

    Only 1/true/yes/on (any case) are true, so "False" or "0" stay false.
    Blank counts as unset.
    """
    value = os.environ.get(name, "").strip().lower()
    if not value:
        return default
    return value in _TRUE_VALUES


# Seconds a web worker keeps its database connection open between requests.
# Below MySQL's wait_timeout, so the server never drops it first.
DEFAULT_DB_CONN_MAX_AGE = 60


def database_connection_options():
    """CONN_MAX_AGE and CONN_HEALTH_CHECKS for the default database.

    Each gunicorn worker (and beat) keeps one connection for
    DB_CONN_MAX_AGE seconds (default 60) instead of connecting, and
    setting the session's isolation level, on every request. Celery
    workers still close theirs after each task. 0 closes it after each
    request, as before #3529. The health check pings a reused
    connection once per request, so one the server dropped is replaced
    instead of failing the request. docs/architecture/deploys.md has the
    connection arithmetic.
    """
    return {
        "CONN_MAX_AGE": max(
            env_int("DB_CONN_MAX_AGE", DEFAULT_DB_CONN_MAX_AGE), 0
        ),
        "CONN_HEALTH_CHECKS": True,
    }


def readonly_database_from_env():
    """The production_readonly alias, or None when it is not configured.

    Used by the *_from_production import commands and for read-only
    debugging. It is only defined when DB_READONLY_USER and
    DB_READONLY_HOST are set, so credentials live in .env, never in code.
    The session is also put in read-only mode, so a write fails even if
    the account has write grants.
    """
    user = env_str("DB_READONLY_USER")
    host = env_str("DB_READONLY_HOST")
    if not user or not host:
        return None
    return {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env_str("DB_READONLY_NAME", "minmatar"),
        "USER": user,
        "PASSWORD": env_str("DB_READONLY_PASSWORD"),
        "HOST": host,
        "PORT": env_str("DB_READONLY_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET SESSION TRANSACTION READ ONLY",
        },
    }


# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get("DEBUG", "False") == "True"

# Whether a staff user who is not a superuser still counts as the Discord bot.
# On until the bot's user is confirmed to hold users.service_account
# (manage.py service_account --list); then set it to False.
SERVICE_ACCOUNT_ALLOW_STAFF = (
    os.environ.get("SERVICE_ACCOUNT_ALLOW_STAFF", "True") == "True"
)

ALLOWED_HOSTS = parse_allowed_hosts(os.environ.get("ALLOWED_HOSTS"), DEBUG)
SITE_URL = os.environ.get("CSRF_TRUSTED_ORIGIN", "http://localhost:8000")
CSRF_TRUSTED_ORIGINS = [
    "https://localhost:8000",
    "http://localhost:8000",
    "https://api.minmatar.org",
    "https://minmatar.org",
]
BROKER_URL = os.environ.get("BROKER_URL", "redis://localhost:6379/1")
CELERYBEAT_SCHEDULER = "django_celery_beat.schedulers.DatabaseScheduler"

WEB_LINK_URL = os.environ.get("WEB_LINK_URL", "https://my.minmatar.org")
# The public origin of this API: the pilot MCP's OAuth issuer and resource
# (agent_access/oauth.py, docs/auth/agent-pilot-sign-in.md).
AGENT_MCP_BASE_URL = os.environ.get(
    "AGENT_MCP_BASE_URL", "https://api.minmatar.org"
)

# Fleet voice (Mumble). The voice service reads access records from Redis
# (VOICE_REDIS_URL, by default database 3 on the cache's Redis; see
# app/settings.py). "memory://" keeps them in-process (tests).
VOICE_REDIS_URL = os.environ.get("VOICE_REDIS_URL", "memory://")
# Shared with the voice service for /api/voice/internal/ (empty disables it).
VOICE_INTERNAL_SECRET = os.environ.get("VOICE_INTERNAL_SECRET", "")
VOICE_HOST = os.environ.get("VOICE_HOST", "voice.minmatar.org")
VOICE_PORT = env_int("VOICE_PORT", 64738)

# DISCORD channel IDs
DISCORD_PEOPLE_TEAM_CHANNEL_ID = env_int(
    "DISCORD_PEOPLE_TEAM_CHANNEL_ID", 1098974756356771870
)
DISCORD_TECHNOLOGY_TEAM_CHANNEL_ID = env_int(
    "DISCORD_TECHNOLOGY_TEAM_CHANNEL_ID", 1174095095537078312
)
DISCORD_APPLICATION_CHANNEL_ID = env_int(
    "DISCORD_APPLICATION_CHANNEL_ID", 1097522187952467989
)
DISCORD_STRUCTURE_PINGS_CHANNEL_ID = env_int(
    "DISCORD_STRUCTURE_PINGS_CHANNEL_ID", 1270780039272595549
)
DISCORD_INDUSTRY_CHANNEL_ID = env_int(
    "DISCORD_INDUSTRY_CHANNEL_ID", 1062178037875081226
)
DISCORD_AARS_FORUM_CHANNEL_ID = env_int(
    "DISCORD_AARS_FORUM_CHANNEL_ID", 1069380111897481256
)
# #help: the bot opens a private ticket thread here for each help request
# (bot/app/settings.py reads the same variable). Agents may post in, and
# close, the threads under it without a post target row.
DISCORD_HELP_CHANNEL_ID = env_int(
    "DISCORD_HELP_CHANNEL_ID", 1183401618943791186
)
# Parent channel for private fleet threads. Unset: the fleet audience's
# channel (#pings for the alliance audience).
DISCORD_PRIVATE_FLEET_CHANNEL_ID = env_int(
    "DISCORD_PRIVATE_FLEET_CHANNEL_ID", 0
)

# ESI
ESI_SSO_CLIENT_ID = os.environ.get("ESI_SSO_CLIENT_ID", "")
ESI_SSO_CLIENT_SECRET = os.environ.get("ESI_SSO_CLIENT_SECRET", "")
ESI_SSO_CALLBACK_URL = os.environ.get("ESI_SSO_CALLBACK_URL", "")
ESI_USER_CONTACT_EMAIL = os.environ.get(
    "ESI_USER_CONTACT_EMAIL", "admin@minmatar.org"
)

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
]

LOGIN_URL = "/oauth2/login/"
LOGOUT_REDIRECT_URL = "/oauth2/login/"

STATIC_ROOT = os.path.join(
    BASE_DIR,
    "static",
)

# Browsers only send the session and CSRF cookies over HTTPS in production.
# Local development (DEBUG on) runs over plain http, so it keeps the defaults.
# pylint: disable=invalid-name
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# Monitoring
ENV = "production"  # pylint: disable=invalid-name
if DEBUG:
    ENV = "development"  # pylint: disable=invalid-name

# Developer-only switches. Each one is forced off unless DEBUG is on, so a
# stray value in a production .env can never enable it. The views check
# DEBUG again at request time (app/dev_switches.py).
#
# FAKE_LOGIN_USER_ID: bypass Discord login and log in as this user ID.
FAKE_LOGIN_USER_ID = (env_str("FAKE_LOGIN_USER_ID") or None) if DEBUG else None

# Local settings only, not for production
if FAKE_LOGIN_USER_ID:
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    CSRF_COOKIE_SECURE = True
    SESSION_ENGINE = "django.contrib.sessions.backends.db"

# pylint: enable=invalid-name
# MOCK_ESI: serve character ESI calls from eveonline/mock_esi.
MOCK_ESI = DEBUG and env_bool("MOCK_ESI")
# SETUP_TEST_DATA: seed local test users and data on startup (app/urls.py).
SETUP_TEST_DATA = DEBUG and env_bool("SETUP_TEST_DATA")

REDDIT_USERNAME = os.environ.get("REDDIT_USERNAME", "")
REDDIT_PASSWORD = os.environ.get("REDDIT_PASSWORD", "")
REDDIT_CLIENT_ID = os.environ.get("REDDIT_CLIENT_ID", "")
REDDIT_SECRET = os.environ.get("REDDIT_SECRET", "")
# Discord user ids DMed when a corporation's Reddit post needs approving.
# Defaults to BearThatCares.
REDDIT_REVIEWER_DISCORD_IDS = [
    i.strip()
    for i in os.environ.get(
        "REDDIT_REVIEWER_DISCORD_IDS", "124039469488799746"
    ).split(",")
    if i.strip()
]

# Notifications (web push / Discord DM / Eve mail)
NOTIFICATIONS_EVE_MAIL_CHARACTER_ID = int(
    os.environ.get("NOTIFICATIONS_EVE_MAIL_CHARACTER_ID", "634915984")
)
NOTIFICATIONS_DISCORD_DM_RATE_PER_SECOND = float(
    os.environ.get("NOTIFICATIONS_DISCORD_DM_RATE_PER_SECOND", "2")
)
NOTIFICATIONS_EVE_MAIL_RATE_PER_SECOND = float(
    os.environ.get("NOTIFICATIONS_EVE_MAIL_RATE_PER_SECOND", "0.5")
)
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "")
VAPID_CONTACT = os.environ.get("VAPID_CONTACT", "")

# Member media publishing (publishing/, docs/media/README.md). Every secret
# stays in the environment; the setup page only says whether it is set.
PUBLISHING_B2_ENDPOINT = env_str("PUBLISHING_B2_ENDPOINT")
PUBLISHING_B2_REGION = env_str("PUBLISHING_B2_REGION")
PUBLISHING_B2_KEY_ID = env_str("PUBLISHING_B2_KEY_ID")
PUBLISHING_B2_APPLICATION_KEY = env_str("PUBLISHING_B2_APPLICATION_KEY")
PUBLISHING_B2_BUCKET = env_str("PUBLISHING_B2_BUCKET")
# The footage library's own bucket, which nothing cleans up
# (docs/media/footage-library.md). Same account and region by default.
FOOTAGE_B2_ENDPOINT = env_str("FOOTAGE_B2_ENDPOINT") or PUBLISHING_B2_ENDPOINT
FOOTAGE_B2_REGION = env_str("FOOTAGE_B2_REGION") or PUBLISHING_B2_REGION
FOOTAGE_B2_KEY_ID = env_str("FOOTAGE_B2_KEY_ID")
FOOTAGE_B2_APPLICATION_KEY = env_str("FOOTAGE_B2_APPLICATION_KEY")
FOOTAGE_B2_BUCKET = env_str("FOOTAGE_B2_BUCKET")
# Fernet keys, newest first, comma-separated (publishing/crypto.py).
PUBLISHING_ENCRYPTION_KEYS = env_str("PUBLISHING_ENCRYPTION_KEYS")
INSTAGRAM_APP_ID = env_str("INSTAGRAM_APP_ID")
INSTAGRAM_APP_SECRET = env_str("INSTAGRAM_APP_SECRET")
# Unified login: the configuration made under the app's Instagram use case.
INSTAGRAM_CONFIG_ID = env_str("INSTAGRAM_CONFIG_ID")
INSTAGRAM_GRAPH_VERSION = env_str("INSTAGRAM_GRAPH_VERSION", "v27.0")
# TikTok for Developers app (Login Kit and the Content Posting API).
TIKTOK_CLIENT_KEY = env_str("TIKTOK_CLIENT_KEY")
TIKTOK_CLIENT_SECRET = env_str("TIKTOK_CLIENT_SECRET")
# Overrides for the media spec check (publishing/specs.py DEFAULT_SPEC); none in production.
PUBLISHING_SPEC: dict = {}
PUBLISHING_YOUTUBE_REDIRECT_URL = env_str(
    "PUBLISHING_YOUTUBE_REDIRECT_URL",
    f"{AGENT_MCP_BASE_URL}/api/publishing/youtube/callback",
)
PUBLISHING_INSTAGRAM_REDIRECT_URL = env_str(
    "PUBLISHING_INSTAGRAM_REDIRECT_URL",
    f"{AGENT_MCP_BASE_URL}/api/publishing/instagram/callback",
)
PUBLISHING_TIKTOK_REDIRECT_URL = env_str(
    "PUBLISHING_TIKTOK_REDIRECT_URL",
    f"{AGENT_MCP_BASE_URL}/api/publishing/tiktok/callback",
)

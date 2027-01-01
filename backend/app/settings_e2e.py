"""
Django settings for the end-to-end stack (frontend/app/testing/e2e/).

The test settings (SQLite, no network, inline Celery, no live Discord or
ESI) served by `runserver` against a file database that `seed_e2e` fills
with the e2e personas. A page that needs ESI, zKill or Discord to render
fails here as it would in a unit test: seed the rows it reads instead.

    E2E_DB=/tmp/e2e.sqlite3 python manage.py runserver 127.0.0.1:8090 \
        --noreload --settings=app.settings_e2e
"""

import os

from app.settings_test import *  # noqa # pylint: disable=wildcard-import
from app.settings_test import BASE_DIR, CORS_ALLOWED_ORIGINS

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("E2E_DB") or BASE_DIR / ".test-db/e2e.sqlite3",
        # The frontend renders pages with several API calls in parallel.
        "OPTIONS": {"timeout": 20},
    }
}

ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
# The browser calls the API from the e2e website's origin (page progress).
CORS_ALLOWED_ORIGINS = [
    *CORS_ALLOWED_ORIGINS,
    *filter(None, [os.environ.get("E2E_FRONTEND_URL")]),
]
# A task that fails (a Discord message, refused here) fails on its own, as it
# does behind the queue, not in the request that started it.
CELERY_TASK_EAGER_PROPAGATES = False
DEBUG = False
# The site offers to add the bot; tests stop at Discord's page.
DISCORD_CLIENT_ID = "e2e-bot"

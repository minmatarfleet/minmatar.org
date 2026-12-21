# Minmatar.org Backend

## Important URLs
1. [Discord Developer Application](https://discord.com/developers/applications)
1. [EVE Developer Application](https://developers.eveonline.com/)
1. [Django](https://www.djangoproject.com/)
1. [Celery](https://docs.celeryq.dev/en/stable/getting-started/introduction.html)


## Quickstart

Local development uses Docker for MariaDB and Redis only. Run Django (and Celery, Beat, etc.) on the host.

1. From the **repo root**, complete setup in the root `README.md` (`.env` files, `pipenv install`, `migrate`, frontend/mobile `npm i`)
1. From the **repo root**, start everything: `./dev.sh` (or `make dev`)

To run only the API from `backend/`:

```bash
pipenv run python manage.py runserver
```

Navigate to `/api/docs` for endpoints or `/admin` for the admin panel.

See also [Discord setup](../docs/developer_discord_setup.md) and [data seeding](../docs/developer_data_seeding.md).

## Setting your user as admin
```python
# pipenv run python manage.py shell_plus
user = User.objects.all()[0]
user.is_superuser = True
user.is_staff = True
user.save()
```

## Making a standalone test user
It is also possible to make and use a standalone test
user that doesn't use Discord for authentication.

```
pipenv run python manage.py shell_plus
```
Then...
```
from authentication import make_test_user
make_test_user(101, "Tester 1", True)
```
replacing parameters (user ID, user name, is SuperUser) as appropriate.

Copy the JWT bearer token.

Run the backend server, and browse to the API documentation page. Click the Authorize button,
paste the token you copied above, and click Authorize.

You should now be able to test the APIs as if you were logged in as that user.

Note that this only works if you have access to the server's secret key.

Also note that some APIs require Discord for correct operation regardless of authentication.

## Testing

### Running backend tests

Run from `backend/`. This is the command CI runs
(`.github/workflows/pr-check.yml`):

```bash
pipenv run python manage.py test --settings=app.settings_test
```

- One app or test: `pipenv run python manage.py test eveonline --settings=app.settings_test`,
  or a dotted path such as `eveonline.tests.test_models.EvePlayerTestCase`.
- CI splits the suite into three jobs (`--shard 1/3` ... `3/3`, `docs/agent-ci-hooks.md`); `--shard` works locally too.
- Faster full runs: add `--parallel 4 --keepdb` and set
  `TEST_DB_NAME=.test-db/test_db.sqlite3` so the migrated SQLite schema is reused.
  Delete `.test-db/` after adding a migration.
- On a pull request, CI also fails when fewer than 80% of the changed lines ran in the tests, and runs the tests
  the pull request's Test plan names on `main` too (`docs/testing/verification.md`). `manage.py seed_e2e`
  seeds the end-to-end stack (`docs/testing/e2e.md`).
- With coverage and the summary file: `./test.sh` (or
  `pipenv run coverage run manage.py test --settings=app.settings_test --testrunner="testrunner.Runner"`
  then `cat testresults.txt`).
- `manage.py test` now defaults to `app.settings_test` when no `--settings` is
  given, and `pipenv run pytest` uses it too (`pytest.ini`). Never run tests with
  `--settings=app.settings`: that is MySQL plus whatever Discord, ESI and Reddit
  tokens your `.env` holds.

What the test settings give you:

- **SQLite**, in memory unless `TEST_DB_NAME` is set. No MySQL rights needed.
- **No network.** `app/test_network_guard.py` blocks every non-loopback
  connection; a test that reaches ESI, zKillboard or Discord fails with
  `NetworkAccessBlocked`. Seed the eveuniverse rows it needs, mock the client,
  or gate the production call with `live_esi_allowed()`. Set
  `ALLOW_NETWORK_IN_TESTS=True` only for a deliberate live run.
- Blank Discord tokens, a placeholder guild, eager Celery, and the developer
  switches (`FAKE_LOGIN_USER_ID`, `MOCK_ESI`, `SETUP_TEST_DATA`) forced off.
  `SETUP_TEST_DATA=True` in `standalone.env` therefore no longer seeds rows
  into the test database.
- New test modules must sit in a package (a folder with `__init__.py`), or
  Django's runner silently skips them. `app/tests/test_test_discovery.py`
  checks this.
- If a `--parallel` failure shows no traceback, rerun that module with
  `--parallel 1`: the worker could not pickle the traceback.

### How the suite deals with Discord and ESI

The backend Python code includes three main external integrations...

1. The database
2. ESI, the Eve Swagger Interface 
3. Discord

In many cases the Django data entities have signals registered that call ESI, Discord or both, 
when changes are made to the database. The signals are not necessarily defined in the same 
package as the entities they are attacjed to.

Due to the deeply interconnected nature of the various parts of the code, the most challenging
aspects of unit testing are generally setting up the necessary test data and mocks, and disabling
signals.

Many of the `TestCase` classes provide helper functions for setting up test data and disabling signals, 
though this is not yet done in a systematic manner.

Mocking of the Discord and ESI clients allows testing of the code without external connectivity to those services. 
The mocks are created using standard Python mocking/patching mechanics.

Note that not all ESI access is performed via the mockable `EsiClient` yet. 
While it is technically possible to mock the existing code, it is much easier to migrate it to use `EsiClient` first.

Because they are invariably mocked in unit tests, the Discord and ESI
client classes are excluded from coverage reporting. 
As they cannot be easily tested, they should contain minimal logic.

Some of the background Celery tasks identify a set of entities and then create another asynchronous task instance for each
of those entities. The outer tasks are therefore generally not tested.

Queues, routing and the task standards (dedupe, `expires`, `cooldown`,
`exclusive`) are in [docs/architecture/celery-queues.md](../docs/architecture/celery-queues.md).

You can also use an annotation to disable signals for a test...
```
import factory
from django.db.models import signals

@factory.django.mute_signals(signals.pre_save, signals.post_save)
```

### Standalone backend server

The backend can run as a standalone server using an embeded sqlite database.

To configure this, set these in `.env` (they only take effect while
`DEBUG=True`; with `DEBUG` off they are ignored)...

```
DEBUG=True
SECRET_KEY=testing
FAKE_LOGIN_USER_ID=1
MOCK_ESI=True
```

In this mode it will automatically create an initial admin user on startup
and display the JWT token for that test user.

Attempts to log in will bypass the Discord login process with that fake user.

Calls to the Eve Swagger Interface (ESI) will be mocked.

## Commands
### Set local environment variables
```for x in $(sed -e 's/#.*//' .env.local | grep '=') ; do export $x ; done``` 

### Run tests with result and coverage reporting
See [Running backend tests](#running-backend-tests). In short: `./test.sh`.

### Setup test data
```
pipenv run python manage.py shell --command="from tech.testdata import setup_test_data; setup_test_data()"
```

### Reference fixtures

Production-like reference data (tribes, doctrines, locations, market config) lives in committed JSON under `fixtures/data/`. Fittings are **not** included — fixture load must not wipe live fits. Sensitive fields (Discord IDs, chiefs, memberships) are stripped at export time.

**Prerequisites:**

1. `pipenv run python manage.py migrate`
2. Load EVE universe types: `pipenv run python manage.py eveuniverse_load_types`

**Load:**

```bash
pipenv run python manage.py load_reference_fixtures
```

Use `--clear` to remove existing reference rows before loading. Use `--skip-eve-type-check` only if you know referenced types exist locally.

**Regenerate (maintainers with `production_readonly` access; set `DB_READONLY_*` in `.env`, see `backend/.env.example`):**

```bash
pipenv run python manage.py export_reference_fixtures
```

`setup_test_data()` remains useful for test users and mock characters/fleets; reference fixtures cover org/market config (not fittings).

### Authorization (PilotFeature)

Product capabilities are gated via `can_use_feature()` with legacy Django-permission fallback. See [../docs/auth/](../docs/auth/README.md) for architecture, feature catalog, and migration docs.

After deploy / migrate:

```bash
pipenv run python manage.py sync_pilot_features
```

### Create a test admin user and display JWT
```
pipenv run python manage.py shell --command="from authentication import make_test_user; make_test_user(101, 'Tester 1', True)"
```

## Code cleanup tasks

* Remove `EveCharacter.is_primary`
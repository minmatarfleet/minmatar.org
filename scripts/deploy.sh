#!/usr/bin/env bash
# Production deploy, run on the host from the repo root after `git pull`
# (.github/workflows/deployment.yml). See docs/architecture/deploys.md.
#
# Migrations run first in a one-off container, while the old app keeps
# serving. Then app and frontend are replaced with `docker rollout`: a new
# container starts next to the old one, edge starts routing to it once it is
# healthy, the old one is drained and stopped. A new container that never
# gets healthy is removed and the old one keeps serving. Everything else is
# recreated with `compose up`. rust (the Storybook at /rust) rolls out the
# same way.
#
# The Celery workers are recreated before app rolls out. A worker that gets a
# task it doesn't know drops the message, so a task added in this release must
# not reach the queues before the workers that run it are up.
#
# The env files (.env, bot/.env, frontend/.env) are written from Doppler
# first, with the read-only tokens in DOPPLER_TOKEN_DIR
# (docs/operations/access-and-secrets.md). If Doppler can't be reached, the
# files already on disk are used.
#
# On failure, the reason is written to DEPLOY_STATUS_FILE; the workflow posts
# it to Discord.
set -euo pipefail

# compose and docker-rollout read the files from COMPOSE_FILE; a local test
# can add an override file (docs/architecture/deploys.md).
export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose-prod.yml}"
DEPLOY_STATUS_FILE="${DEPLOY_STATUS_FILE:-$HOME/.minmatar-deploy-status}"
ROLLOUT_VERSION=v0.14
ROLLOUT_SHA256=cdeaba6ae9eee3b0b606286e585bbda6787283d801a6ad6d9b9d2bc347fda05b
# Healthcheck interval (5s) x retries (3) for edge to drop the old container,
# plus time for its in-flight requests to finish.
PRE_STOP_HOOK="touch /tmp/drain && sleep 20"
# Migrations have already run, so a new container only has to boot.
HEALTHY_TIMEOUT=180
BUILD_CACHE_LIMIT=60GB
ROLLOUT_SERVICES=(app frontend rust)
DOPPLER_TOKEN_DIR="${DOPPLER_TOKEN_DIR:-/etc/doppler}"
# Doppler project -> the env file Compose reads.
DOPPLER_ENV_FILES=(
    "minmatar-backend:.env"
    "minmatar-bot:bot/.env"
    "minmatar-frontend:frontend/.env"
)

step=""
released=()

report_failure() {
    local status=$?
    if [ "$status" -eq 0 ]; then
        rm -f "$DEPLOY_STATUS_FILE"
        return
    fi
    local still_up="The site is still on the previous release."
    if [ "${#released[@]}" -gt 0 ]; then
        still_up="Already on the new release: ${released[*]}. Everything else is on the previous one."
    fi
    local reason
    case "$step" in
        secrets) reason="A secret in Doppler can't be written to an env file (see the deploy log for its name). Nothing was changed. $still_up" ;;
        install) reason="docker-rollout could not be installed. Nothing was changed. $still_up" ;;
        build) reason="The images did not build. Nothing was changed. $still_up" ;;
        migrate) reason="Migrations failed. $still_up A MySQL migration that stopped partway is not rolled back, so check the schema." ;;
        tasks) reason="The new release's Celery tasks did not load, so the workers would not start. Nothing was replaced. $still_up" ;;
        workers) reason="The Celery workers did not all restart, so some may still be on the previous release. $still_up" ;;
        rollout:*) reason="The new ${step#rollout:} container was not healthy within ${HEALTHY_TIMEOUT}s, so it was removed. $still_up" ;;
        recreate) reason="The first deploy with edge failed while recreating the stack. The site may be down." ;;
        others) reason="app, frontend and the Celery workers are on the new release, but beat, the bot or another service did not restart." ;;
        prune) reason="The new release is live; only the image cleanup failed." ;;
        *) reason="The deploy failed (exit $status)." ;;
    esac
    echo "DEPLOY_REASON: $reason" > "$DEPLOY_STATUS_FILE"
    echo "==> $reason" >&2
}
trap report_failure EXIT

install_rollout() {
    local plugin="${DOCKER_CONFIG:-$HOME/.docker}/cli-plugins/docker-rollout"
    if [ -x "$plugin" ] && echo "$ROLLOUT_SHA256  $plugin" | sha256sum --check --status; then
        return
    fi
    echo "==> Installing docker-rollout $ROLLOUT_VERSION"
    mkdir -p "$(dirname "$plugin")"
    curl -fsSL "https://raw.githubusercontent.com/wowu/docker-rollout/$ROLLOUT_VERSION/docker-rollout" -o "$plugin.tmp"
    echo "$ROLLOUT_SHA256  $plugin.tmp" | sha256sum --check --status
    chmod +x "$plugin.tmp"
    mv "$plugin.tmp" "$plugin"
}

step=secrets
for entry in "${DOPPLER_ENV_FILES[@]}"; do
    python3 "$(dirname "$0")/env_from_doppler.py" \
        "$DOPPLER_TOKEN_DIR/${entry%%:*}.token" "${entry#*:}"
done

step=install
install_rollout

step=build
docker compose build

step=migrate
echo "==> Running migrations"
# traefik.enable=false: edge must never route to this one-off container.
docker compose run --rm --no-deps -l traefik.enable=false app \
    sh -c "python3 manage.py migrate --noinput && python3 manage.py sync_pilot_features"

# The workers restart before app's healthcheck has run on the new release, so
# load every task module the way a worker does first. A release that can't
# stops here, with nothing replaced.
step=tasks
echo "==> Loading the Celery tasks"
# Same image as the workers (backend/Dockerfile); traefik.enable=false as above.
docker compose run --rm --no-deps -l traefik.enable=false app \
    python3 manage.py shell -c "from app.celery import app; app.loader.import_default_modules()"

if [ -z "$(docker compose ps --quiet edge)" ]; then
    # First deploy with edge: app and frontend still hold the host ports, so
    # this one is a plain recreate with a short outage.
    step=recreate
    echo "==> edge is not running, recreating the whole stack"
    docker compose up -d
else
    # edge reads the Docker API through docker-proxy, so the proxy is up
    # before edge (re)starts: an edge without it routes nothing. Both are
    # no-ops unless their own config changed.
    docker compose up -d --no-deps docker-proxy
    sleep "${PROXY_SETTLE_SECONDS:-3}"
    docker compose up -d --no-deps edge
    # Workers first: once app is on the new release it can queue tasks that
    # only the new workers know, and an old worker discards those.
    step=workers
    mapfile -t workers < <(docker compose config --services | grep -xE 'celery(-.+)?' || true)
    if [ "${#workers[@]}" -gt 0 ]; then
        echo "==> Restarting the Celery workers"
        # One command each: in a single `compose up` no worker starts until
        # the slowest one has stopped, so one long task would pause them all.
        restarts=()
        for worker in "${workers[@]}"; do
            docker compose up -d --no-deps "$worker" &
            restarts+=("$!")
        done
        failed=()
        for i in "${!workers[@]}"; do
            if wait "${restarts[$i]}"; then
                released+=("${workers[$i]}")
            else
                failed+=("${workers[$i]}")
            fi
        done
        if [ "${#failed[@]}" -gt 0 ]; then
            echo "==> Did not restart: ${failed[*]}" >&2
            exit 1
        fi
    fi
    for service in "${ROLLOUT_SERVICES[@]}"; do
        step="rollout:$service"
        # docker rollout only replaces stopped containers when the service has
        # any (e.g. a `compose run` without --rm) and exits 0 without touching
        # the running one, so clear them first.
        stopped=$(docker compose ps -a --quiet --status exited --status created --status dead "$service")
        if [ -n "$stopped" ]; then
            echo "==> Removing stopped $service containers"
            # shellcheck disable=SC2086 # one ID per word
            docker rm $stopped
        fi
        echo "==> Rolling out $service"
        docker rollout --timeout "$HEALTHY_TIMEOUT" --pre-stop-hook "$PRE_STOP_HOOK" "$service"
        released+=("$service")
    done
    step=others
    mapfile -t others < <(docker compose config --services | grep -vxE "edge|docker-proxy|celery(-.+)?|$(IFS='|'; echo "${ROLLOUT_SERVICES[*]}")")
    docker compose up -d --no-deps "${others[@]}"
fi

# A local test sets KEEP_IMAGES=1 so it doesn't prune the machine's images.
step=prune
if [ -z "${KEEP_IMAGES:-}" ]; then
    # What Docker holds, in the deploy log, before and after the cleanup.
    docker system df || true
    docker image prune -a -f
    # Image prune leaves the build cache; a week of it keeps builds fast.
    docker builder prune -f --filter until=168h
    # A busy week is hundreds of GB of cache, so cap its size too: this
    # deletes the least recently used until it fits. Newer Docker calls the
    # flag --reserved-space and still accepts this name.
    docker builder prune -f --keep-storage "$BUILD_CACHE_LIMIT"
    docker system df || true
fi

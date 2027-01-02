// Start the end-to-end stack: the Django backend on a seeded SQLite database
// (app.settings_e2e + seed_e2e) and the Astro dev server pointed at it.
//
// `root` is a repository checkout: the e2e runner starts its own checkout,
// and scripts/verify_test_plan.py starts the base branch's to show that a
// new test fails there. Both servers listen on 127.0.0.1 only.

import { spawn, spawnSync } from 'node:child_process'
import { copyFileSync, existsSync, mkdirSync, openSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'

const BACKEND_READY = '/api/fleets/v3'

// Real formats, so dates render as they do in production.
const FRONTEND_ENV = {
    DATETIME_FORMAT: JSON.stringify({ weekday: 'short', year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', hourCycle: 'h23', minute: '2-digit' }),
    DATETIME_FORMAT_SHORT: JSON.stringify({ month: 'short', day: 'numeric', hour: 'numeric', hourCycle: 'h23', minute: '2-digit' }),
    DATE_FORMAT: JSON.stringify({ weekday: 'short', year: 'numeric', month: 'short', day: 'numeric' }),
    DATE_FORMAT_SHORT: JSON.stringify({ year: 'numeric', month: 'short', day: 'numeric' }),
    RETRYING_TIME_SECONDS: '30',
    RETRYING_TIME_INCREMENT_SECONDS: '5',
    PROD_ERROR_MESSAGES: 'false',
    SENTRY_DSN: '',
    SENTRY_PROJECT: '',
    SENTRY_AUTH_TOKEN: '',
    TURSO_DATABASE_URL: '',
    TURSO_AUTH_TOKEN: '',
    // Web push off: .env.BUILDONLY's placeholders aren't valid VAPID values.
    VAPID_PUBLIC_KEY: '',
    VAPID_PRIVATE_KEY: '',
    VAPID_CONTACT: '',
}

/** KEY="value" lines of an env file. */
export function read_env_file(path) {
    const env = {}
    if (!existsSync(path)) return env
    for (const line of readFileSync(path, 'utf8').split('\n')) {
        const match = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/)
        if (!match) continue
        env[match[1]] = match[2].replace(/^(['"])(.*)\1$/, '$2')
    }
    return env
}

/**
 * The backend's Python: E2E_PYTHON, else root/backend/.venv (which
 * scripts/ci_local.py links where there is no pipenv), else pipenv's.
 */
export function backend_python(root) {
    if (process.env.E2E_PYTHON) return process.env.E2E_PYTHON
    const linked = join(root, 'backend', '.venv', 'bin', 'python')
    if (existsSync(linked)) return linked
    const found = spawnSync('pipenv', ['--venv'], {
        cwd: join(root, 'backend'),
        encoding: 'utf8',
        env: { ...process.env, PIPENV_VERBOSITY: '-1' },
    })
    if (found.status !== 0) {
        throw new Error(`No backend virtualenv in ${root}/backend: run \`pipenv sync --dev\` there, or set E2E_PYTHON.`)
    }
    return join(found.stdout.trim(), 'bin', 'python')
}

/** The main checkout of a git worktree (where the SDE usually is). */
function main_checkout(root) {
    const found = spawnSync('git', ['rev-parse', '--path-format=absolute', '--git-common-dir'], { cwd: root, encoding: 'utf8' })
    return found.status === 0 ? dirname(found.stdout.trim()) : root
}

/**
 * The SDE snapshot for pages that read ship and item data, when there is
 * one: SDE_PATH, else this checkout's or the main checkout's (worktrees
 * don't have the 550 MB file). Routes that need it are skipped without it.
 */
export function sde_path(root) {
    const builds = ['sde-3857798.sqlite', 'sde-3409592.sqlite', 'sde-3316380.sqlite']
    const candidates = [
        process.env.SDE_PATH,
        ...[root, main_checkout(root)].flatMap((dir) => builds.map((name) => join(dir, 'frontend/app/src/data', name))),
    ].filter(Boolean)
    // Other worktrees' copies can be empty files.
    return candidates.find((path) => {
        try {
            return statSync(path).size > 0
        } catch {
            return false
        }
    })
}

/** The website proves itself to the backend with it (referral views). */
const SHARED_SECRET = 'e2e'

function backend_env(db, frontend_url = '') {
    const env = { ...process.env, E2E_DB: db, E2E_FRONTEND_URL: frontend_url, SHARED_SECRET, PIPENV_VERBOSITY: '-1' }
    delete env.SETUP_TEST_DATA
    delete env.DJANGO_SETTINGS_MODULE
    return env
}

function run(python, args, cwd, env) {
    const done = spawnSync(python, args, { cwd, env, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 })
    if (done.status !== 0) {
        throw new Error(`${args.join(' ')} failed in ${cwd}:\n${(done.stdout + done.stderr).slice(-4000)}`)
    }
    return done.stdout
}

/**
 * A migrated, empty database for this run.
 *
 * scripts/ci_local.py keeps a template that only ever gets migrations
 * (backend/.test-db/template.sqlite3); copying it skips ~3 minutes of
 * migrating. Without one, ci_test_db.py creates it.
 */
function fresh_database(python, root, work_dir) {
    const backend = join(root, 'backend')
    const template = process.env.E2E_TEMPLATE_DB || join(backend, '.test-db/template.sqlite3')
    const env = backend_env('')
    mkdirSync(dirname(template), { recursive: true })
    run(python, ['ci_test_db.py', 'check', template], backend, env)
    run(python, ['ci_test_db.py', 'migrate', template], backend, env)
    run(python, ['ci_test_db.py', 'record', template], backend, env)
    const db = join(work_dir, 'e2e.sqlite3')
    copyFileSync(template, db)
    return db
}

async function wait_for(url, seconds, label, log) {
    const deadline = Date.now() + seconds * 1000
    let last = ''
    while (Date.now() < deadline) {
        try {
            const response = await fetch(url, { redirect: 'manual', signal: AbortSignal.timeout(60_000) })
            if (response.status < 500) return
            last = `HTTP ${response.status}`
        } catch (error) {
            last = String(error.cause?.code ?? error.message)
        }
        await new Promise((resolve) => setTimeout(resolve, 1000))
    }
    const tail = existsSync(log) ? readFileSync(log, 'utf8').split('\n').slice(-40).join('\n') : ''
    throw new Error(`${label} did not start on ${url} in ${seconds}s (${last}). Log ${log}:\n${tail}`)
}

/** Where a kept website (`keep_site`) records itself, one file per port. */
export function site_state_path(frontend_port) {
    return join(tmpdir(), `minmatar-e2e-site-${frontend_port}.json`)
}

function alive(pid) {
    try {
        process.kill(pid, 0)
        return true
    } catch {
        return false
    }
}

/**
 * The website kept by an earlier run on this port, when it is still running
 * from the same checkout and answering: { pid, log }. Else null.
 */
export async function kept_site(root, frontend_port) {
    const path = site_state_path(frontend_port)
    if (!existsSync(path)) return null
    let state
    try {
        state = JSON.parse(readFileSync(path, 'utf8'))
    } catch {
        return null
    }
    if (state.root !== root || !alive(state.pid)) {
        rmSync(path, { force: true })
        return null
    }
    try {
        await fetch(`http://127.0.0.1:${frontend_port}/`, { redirect: 'manual', signal: AbortSignal.timeout(30_000) })
    } catch {
        return null
    }
    return state
}

/** Stop the website an earlier `keep_site` run left running on this port. */
export function stop_kept_site(frontend_port) {
    const path = site_state_path(frontend_port)
    if (!existsSync(path)) return false
    try {
        const { pid } = JSON.parse(readFileSync(path, 'utf8'))
        if (alive(pid)) process.kill(pid, 'SIGTERM')
    } catch {
        // A broken state file: nothing to stop.
    }
    rmSync(path, { force: true })
    return true
}

/**
 * Start both servers. Resolves to { base_url, api_url, personas, stop }.
 * personas: { admin, member, outsider, coordinator } -> { user_id, token }.
 *
 * `keep_site`: leave the website (astro dev, the slow part to start and
 * warm) running after the run, and reuse it on the next run from the same
 * checkout. The backend and its database are always new, so every run still
 * starts from the same seeded data.
 */
export async function start_stack({ root, work_dir, backend_port = 8090, frontend_port = 4390, keep_site = false }) {
    mkdirSync(work_dir, { recursive: true })
    const python = backend_python(root)
    const backend = join(root, 'backend')
    const frontend = join(root, 'frontend/app')
    const db = fresh_database(python, root, work_dir)

    const seeded = run(python, ['manage.py', 'seed_e2e', '--settings=app.settings_e2e'], backend, backend_env(db))
    const { personas } = JSON.parse(seeded.trim().split('\n').pop())

    const children = []
    const stop = () => {
        for (const child of children) {
            if (child.exitCode === null) child.kill('SIGTERM')
        }
    }
    process.once('exit', stop)

    const sde = sde_path(root)
    const backend_log = join(work_dir, 'backend.log')
    const api_url = `http://127.0.0.1:${backend_port}`
    const base_url = `http://127.0.0.1:${frontend_port}`
    children.push(
        spawn(python, ['manage.py', 'runserver', `127.0.0.1:${backend_port}`, '--noreload', '--settings=app.settings_e2e'], {
            cwd: backend,
            // The jump planner's star map comes from the same file as the website's.
            env: { ...backend_env(db, base_url), EVE_SDE_SQLITE_PATH: sde ?? '' },
            stdio: ['ignore', openSync(backend_log, 'w'), openSync(backend_log, 'a')],
        }),
    )

    const kept = keep_site ? await kept_site(root, frontend_port) : null
    const frontend_log = kept ? kept.log : join(work_dir, 'frontend.log')
    const env = {
        ...process.env,
        ...read_env_file(join(frontend, '.env.BUILDONLY')),
        ...FRONTEND_ENV,
        API_URL: api_url,
        API_PUBLIC_URL: api_url,
        APP_URL: base_url,
        EVE_API_URL: 'https://esi.evetech.net/latest',
        SHARED_SECRET,
        ...(sde ? { SDE_PATH: sde } : {}),
    }
    // Astro reads .env too; the explicit values above win over it.
    if (!kept) {
        // --ignore-lock: without it Astro moves the server to the background when an AI agent runs
        // this, out of reach of stop(), and the next run would test the old code.
        const site = spawn(join(frontend, 'node_modules/.bin/astro'), ['dev', '--host', '127.0.0.1', '--port', String(frontend_port), '--ignore-lock'], {
            cwd: frontend,
            env,
            stdio: ['ignore', openSync(frontend_log, 'w'), openSync(frontend_log, 'a')],
            detached: keep_site,
        })
        if (keep_site) {
            site.unref()
            writeFileSync(site_state_path(frontend_port), JSON.stringify({ root, pid: site.pid, log: frontend_log }))
        } else {
            children.push(site)
        }
    }

    try {
        await wait_for(api_url + BACKEND_READY, 90, 'The backend', backend_log)
        await wait_for(base_url + '/', 240, 'The website', frontend_log)
    } catch (error) {
        stop()
        throw error
    }
    return {
        base_url,
        api_url,
        personas,
        stop,
        has_sde: Boolean(sde),
        reused_site: Boolean(kept),
        logs: { backend: backend_log, frontend: frontend_log },
    }
}

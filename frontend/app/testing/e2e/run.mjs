#!/usr/bin/env node
// Run the end-to-end tests: start the stack (stack.mjs), load the specs in
// specs/*.e2e.mjs, and run each test in Chromium.
//
//     node testing/e2e/run.mjs                      # every test
//     node testing/e2e/run.mjs --list               # titles, no stack
//     node testing/e2e/run.mjs --grep 'GET /fleets/ as member'
//     node testing/e2e/run.mjs --shots ../../e2e-shots --json results.json
//     node testing/e2e/run.mjs --root /path/to/other/checkout
//
// A test is named `frontend/app/testing/e2e/specs/<file> > <title>`, which
// is how a pull request's test plan cites it (docs/testing/verification.md).
// --root starts the servers from another checkout (scripts/verify_test_plan.py
// uses it to run this branch's tests against the base branch) while the
// specs still come from this one.
//
// Prints `ok - <name>` or `not ok - <name>` per test and exits 1 on any
// failure. Needs Chromium: `npx playwright install chromium`.

import { mkdirSync, readdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { parseArgs } from 'node:util'

import { _load_into, _registered, make_fixture, warm_up } from './harness.mjs'
import { closest_names, collapse } from './report.mjs'

const HERE = dirname(fileURLToPath(import.meta.url))
const REPO = resolve(HERE, '../../../..')
const SPECS = join(HERE, 'specs')

const { values: args } = parseArgs({
    options: {
        root: { type: 'string', default: REPO },
        file: { type: 'string', multiple: true, default: [] },
        grep: { type: 'string', multiple: true, default: [] },
        json: { type: 'string' },
        shots: { type: 'string' },
        work: { type: 'string' },
        list: { type: 'boolean', default: false },
        'backend-port': { type: 'string', default: process.env.E2E_BACKEND_PORT ?? '8090' },
        'frontend-port': { type: 'string', default: process.env.E2E_FRONTEND_PORT ?? '4390' },
    },
})

/** `frontend/app/testing/e2e/specs/x.e2e.mjs > title` */
export function test_name(test) {
    return `${relative(REPO, test.file)} > ${test.title}`
}

// A name cited with a typographic apostrophe (’) still matches.
const straight = (text) => text.replaceAll('\u2019', "'")

function wanted(test) {
    if (!args.grep.length) return true
    const name = straight(test_name(test))
    const title = straight(test.title)
    return args.grep.map(straight).some((pattern) => pattern === name || pattern === title)
}

async function load_specs() {
    const files = args.file.length
        ? args.file.map((file) => resolve(file))
        : readdirSync(SPECS)
              .filter((name) => name.endsWith('.e2e.mjs'))
              .sort()
              .map((name) => join(SPECS, name))
    for (const file of files) {
        _load_into(file)
        await import(pathToFileURL(file).href)
    }
    return _registered()
}

/** Each persona's /me/gates answer, which the site's can(gates, …) reads. */
async function write_personas(stack, path) {
    const gates = {}
    for (const [name, persona] of Object.entries(stack.personas)) {
        try {
            const response = await fetch(`${stack.api_url}/api/users/me/gates`, {
                headers: { Authorization: `Bearer ${persona.token}` },
            })
            const body = await response.json()
            gates[name] = {
                is_superuser: body.legacy?.is_superuser,
                permissions: body.legacy?.permissions,
                features: body.features,
                gate_source: body.gate_source,
            }
        } catch (error) {
            gates[name] = { error: String(error) }
        }
    }
    writeFileSync(path, JSON.stringify(gates, null, 2) + '\n')
}

async function main() {
    const all = await load_specs()
    const tests = all.filter(wanted)
    if (args.list) {
        for (const test of tests) console.log(test_name(test))
        return 0
    }
    if (!tests.length) {
        console.error(`No e2e test matches ${args.grep.join(', ') || 'anything'}. --grep takes a whole name or title.`)
        const names = all.map(test_name)
        for (const pattern of args.grep) {
            const near = closest_names(pattern, names)
            if (near.length) console.error(`Closest to "${pattern}":\n${near.map((name) => `  ${name}`).join('\n')}`)
        }
        return 1
    }

    const work_dir = resolve(args.work ?? join(tmpdir(), `e2e-${process.pid}`))
    if (args.shots) mkdirSync(args.shots, { recursive: true })
    const { start_stack } = await import('./stack.mjs')
    const { chromium } = await import('playwright')

    console.log(`e2e: starting the stack from ${args.root} (logs in ${work_dir})`)
    const stack = await start_stack({
        root: resolve(args.root),
        work_dir,
        backend_port: Number(args['backend-port']),
        frontend_port: Number(args['frontend-port']),
    })
    stack.personas_file = join(work_dir, 'personas.json')
    await write_personas(stack, stack.personas_file)
    const browser = await chromium.launch()
    await warm_up(browser, stack)
    const results = []
    try {
        for (const test of tests) {
            const name = test_name(test)
            if (test.needs_sde && !stack.has_sde) {
                results.push({ name, status: 'skipped', problems: ['no SDE snapshot (SDE_PATH)'] })
                console.log(`ok - ${name} # SKIP no SDE snapshot`)
                continue
            }
            const started = Date.now()
            const { fixture, remaining, close } = make_fixture({ browser, stack, shots_dir: args.shots, shoot: Boolean(args.shots) })
            let problems = []
            try {
                await test.body(fixture)
                problems = remaining()
            } catch (error) {
                problems = [...remaining(), `${error.name}: ${error.message}`]
            } finally {
                await close()
            }
            const status = problems.length ? 'failed' : 'passed'
            results.push({ name, status, problems, seconds: (Date.now() - started) / 1000 })
            console.log(`${status === 'passed' ? 'ok' : 'not ok'} - ${name}`)
            for (const problem of collapse(problems)) console.log(`    # ${problem}`)
        }
    } finally {
        await browser.close()
        stack.stop()
    }

    if (args.json) writeFileSync(args.json, JSON.stringify({ root: args.root, results }, null, 2) + '\n')
    const failed = results.filter((result) => result.status === 'failed')
    console.log(`e2e: ${results.length - failed.length} of ${results.length} passed`)
    if (failed.length) console.log(`e2e: server logs in ${work_dir}; each persona's gates in ${stack.personas_file}`)
    return failed.length ? 1 : 0
}

main().then(
    (code) => process.exit(code),
    (error) => {
        console.error(error.stack || String(error))
        process.exit(1)
    },
)

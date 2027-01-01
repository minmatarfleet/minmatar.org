// How run.mjs schedules tests when --concurrency is above 1.
//
// Tests run in the order the specs register them, as they always have. A run
// of consecutive tests registered with `read_only: true` (the smoke matrix:
// page loads that change nothing) runs as one block, up to `concurrency` at a
// time. Every other test runs alone, in its place, so a test that writes data
// sees exactly the data it saw when everything ran one at a time.

/**
 * Split tests into steps, in order. A step is a list of tests that may run
 * side by side: a run of read-only tests, or one test on its own.
 */
export function plan_steps(tests, concurrency) {
    const steps = []
    let block = []
    const flush = () => {
        if (block.length) steps.push(block)
        block = []
    }
    for (const test of tests) {
        if (concurrency > 1 && test.read_only) {
            block.push(test)
        } else {
            flush()
            steps.push([test])
        }
    }
    flush()
    return steps
}

/**
 * Run `work(item)` for every item, at most `limit` at a time. Resolves to
 * the results in the items' order, whatever order they finished in.
 */
export async function run_limited(items, limit, work) {
    const results = new Array(items.length)
    let next = 0
    async function worker() {
        while (next < items.length) {
            const index = next++
            results[index] = await work(items[index], index)
        }
    }
    const workers = Array.from({ length: Math.max(1, Math.min(limit, items.length)) }, worker)
    await Promise.all(workers)
    return results
}

/** The routes and personas a test visits, read from its title (`GET /x/ as member`). */
function smoke_target(title) {
    const match = title.match(/^GET (\S+) as (\S+)/)
    return match ? { path: match[1], persona: match[2] } : null
}

/**
 * The tests to run for a change to some spec files: every test in those
 * files, plus every test elsewhere that visits one of the same pages or uses
 * one of the same personas in a spec file that writes data (one that isn't
 * all read-only). `read_file(file)` returns a spec file's source, used to
 * find the paths and personas it visits.
 */
export function related_tests(tests, changed_files, read_file) {
    const changed = new Set(changed_files)
    const chosen = tests.filter((test) => changed.has(test.file))
    if (!chosen.length) return []
    const paths = new Set()
    const personas = new Set()
    for (const file of changed) {
        const text = read_file(file) ?? ''
        for (const match of text.matchAll(VISIT)) {
            personas.add(match[1])
            paths.add(match[2].split('?')[0])
        }
    }
    const writers = new Set(tests.filter((test) => !test.read_only).map((test) => test.file))
    for (const test of tests) {
        if (changed.has(test.file)) continue
        const target = smoke_target(test.title)
        if (target && paths.has(target.path)) {
            chosen.push(test)
            continue
        }
        if (!writers.has(test.file)) continue
        const text = read_file(test.file) ?? ''
        const shares_persona = [...personas].some((persona) => text.includes(`'${persona}'`))
        const shares_path = [...paths].some((path) => text.includes(path))
        if (shares_persona || shares_path) chosen.push(test)
    }
    // Keep the registration order.
    const keep = new Set(chosen)
    return tests.filter((test) => keep.has(test))
}

const VISIT = /visit\(\s*['"`]([\w-]+)['"`]\s*,\s*['"`]([^'"`]+)['"`]/g

/** `"2/3"` -> { index: 2, total: 3 }; null without a shard. */
export function parse_shard(value) {
    if (!value) return null
    const [, index, total] = (value.match(/^(\d+)\/(\d+)$/) ?? []).map(Number)
    if (!(index >= 1 && index <= total)) throw new Error(`--shard ${value}: expected I/N with 1 <= I <= N`)
    return { index, total }
}

// Rough seconds a test takes in CI, to balance shards: one in a spec that
// isn't in timings.json yet, and a smoke page load at the default concurrency.
const WRITER_SECONDS = 2.5
const READ_ONLY_SECONDS = 0.6

/**
 * The part of the tests shard `index` of `total` runs, in their usual order.
 * The same tests and timings always split the same way, and every test is in
 * exactly one shard.
 *
 * Specs with a test that isn't read-only are cut into `total` runs of
 * neighbours that take about as long: a spec is never split, and each one
 * runs after the same specs as in a whole run, or fewer. Every shard has its
 * own database, so a spec must pass without the ones before it. Read-only
 * tests then go one by one to the lightest shard.
 *
 * `timings` maps a spec's file name to its seconds in CI (timings.json).
 */
export function shard_tests(tests, { index, total }, timings = {}) {
    const files = [...new Set(tests.filter((test) => !test.read_only).map((test) => test.file))]
    const seconds = files.map(
        (file) => timings[file.split('/').pop()] || WRITER_SECONDS * tests.filter((test) => test.file === file).length,
    )
    const all_seconds = seconds.reduce((sum, value) => sum + value, 0)
    const loads = new Array(total).fill(0)
    const shard_of = new Map()
    let before = 0
    files.forEach((file, i) => {
        // The shard that the middle of this spec falls in.
        const shard = Math.min(total - 1, Math.floor(((before + seconds[i] / 2) * total) / all_seconds))
        shard_of.set(file, shard)
        loads[shard] += seconds[i]
        before += seconds[i]
    })
    return tests.filter((test) => {
        let shard = shard_of.get(test.file)
        if (shard === undefined) {
            shard = loads.indexOf(Math.min(...loads))
            loads[shard] += READ_ONLY_SECONDS
        }
        return shard === index - 1
    })
}

/** timings.json from the results of a run's shards: spec file name -> seconds. */
export function spec_timings(results) {
    const seconds = {}
    for (const { name, seconds: taken = 0 } of results) {
        const file = name.split(' > ')[0].split('/').pop()
        seconds[file] = (seconds[file] ?? 0) + taken
    }
    return Object.fromEntries(Object.keys(seconds).sort().map((file) => [file, Math.round(seconds[file])]))
}

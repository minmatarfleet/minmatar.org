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

// Rough seconds a test takes in CI, to balance shards: a test that clicks and
// waits, and a smoke page load at the default concurrency.
const WRITER_SECONDS = 2.5
const READ_ONLY_SECONDS = 0.75

const VISIT = /visit\(\s*['"`]([\w-]+)['"`]\s*,\s*['"`]([^'"`]+)['"`]/g

/**
 * The spec files whose tests must stay together, as lists of files: files
 * with a test that isn't read-only, joined when they share a persona or a
 * page (so what one leaves behind still meets the other, as in one run).
 */
export function writer_groups(tests, read_file) {
    const files = [...new Set(tests.filter((test) => !test.read_only).map((test) => test.file))]
    const sources = new Map(files.map((file) => [file, read_file(file) ?? '']))
    const marks = new Set()
    for (const text of sources.values()) {
        for (const [, persona, path] of text.matchAll(VISIT)) {
            marks.add(`'${persona}'`)
            marks.add(path.split(/[?#]/)[0])
        }
    }
    marks.delete('/')   // in every path, so it says nothing
    let groups = files.map((file) => [file])
    for (const mark of marks) {
        const touched = groups.filter((group) => group.some((file) => sources.get(file).includes(mark)))
        if (touched.length < 2) continue
        groups = [...groups.filter((group) => !touched.includes(group)), touched.flat()]
    }
    return groups
}

/** `"2/3"` -> { index: 2, total: 3 }; null without a shard. */
export function parse_shard(value) {
    if (!value) return null
    const [, index, total] = (value.match(/^(\d+)\/(\d+)$/) ?? []).map(Number)
    if (!(index >= 1 && index <= total)) throw new Error(`--shard ${value}: expected I/N with 1 <= I <= N`)
    return { index, total }
}

/**
 * The part of the tests shard `index` of `total` runs, in their usual order.
 * The same tests and specs always split the same way, and every test is in
 * exactly one shard. A writer group (above) is never split; read-only tests
 * go one by one to the lightest shard.
 */
export function shard_tests(tests, { index, total }, read_file) {
    const units = writer_groups(tests, read_file).map((files) => tests.filter((test) => files.includes(test.file)))
    const grouped = new Set(units.flat())
    units.push(...tests.filter((test) => !grouped.has(test)).map((test) => [test]))
    const weight = (unit) => unit.reduce((sum, test) => sum + (test.read_only ? READ_ONLY_SECONDS : WRITER_SECONDS), 0)
    const loads = new Array(total).fill(0)
    const mine = new Set()
    // Heaviest first; the sort is stable, so ties keep the registration order.
    for (const unit of units.sort((a, b) => weight(b) - weight(a))) {
        const shard = loads.indexOf(Math.min(...loads))
        loads[shard] += weight(unit)
        if (shard === index - 1) for (const test of unit) mine.add(test)
    }
    return tests.filter((test) => mine.has(test))
}

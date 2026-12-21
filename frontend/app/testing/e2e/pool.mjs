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
        for (const match of text.matchAll(/visit\(\s*['"`]([\w-]+)['"`]\s*,\s*['"`]([^'"`]+)['"`]/g)) {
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

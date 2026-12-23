// Runs every Rust story in a real browser against a running Rust server
// (`npm run rust:serve`, or the dev server): each story must render without a
// page error and its play() test must pass, with Alpine, htmx and tippy loaded
// as on the site. Accessibility (axe) results are reported per story.
//
//   node rust/browser_test.mjs [base_url] [--a11y-strict] [--filter=forms/] [--changed=origin/main] [--retry]
//
// base_url defaults to http://127.0.0.1:6007/rust/. --changed runs only the
// stories that the files changed since that commit can affect (related.mjs).
// --retry replays a failed story alone once the others are done: on a small
// machine a story can miss its timeout beside three others. CI doesn't use it.
// Exits 1 on any failure.
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { changed_since, related_stories } from './related.mjs'
import { replay_failed } from './replay.mjs'
import { fetch_offsite, launch_chromium } from '../testing/helpers/browser.mjs'

const args = process.argv.slice(2)
const base_url = (args.find((arg) => !arg.startsWith('--')) ?? 'http://127.0.0.1:6007/rust/').replace(/\/?$/, '/')
const a11y_strict = args.includes('--a11y-strict')
const filter = args.find((arg) => arg.startsWith('--filter='))?.slice('--filter='.length)
const base = args.find((arg) => arg.startsWith('--changed='))?.slice('--changed='.length)
const APP_DIR = fileURLToPath(new URL('..', import.meta.url))
const related = base ? related_stories(APP_DIR.replace(/\/$/, ''), changed_since(APP_DIR, base)) : 'all'
const STORY_TIMEOUT = 20_000
const retry = args.includes('--retry')
const WORKERS = Number(process.env.RUST_BROWSER_WORKERS ?? 4)

const index = await (await fetch(new URL('index.json', base_url))).json()
const stories = Object.values(index.entries)
    .filter((entry) => entry.type === 'story')
    .filter((entry) => related === 'all' || related.includes(entry.importPath.replace(/^\.\//, '')))
    .filter((entry) => !filter || entry.importPath.includes(filter) || entry.id.includes(filter))

if (stories.length === 0 && base) {
    console.log(`No story uses the files changed since ${base}.`)
    process.exit(0)
}
if (stories.length === 0) {
    console.error(`No stories at ${base_url}index.json`)
    process.exit(1)
}

const browser = await launch_chromium(chromium)
let results = []

// The CDN libraries, fetched once for every worker's page.
const libraries = new Map()
async function serve_library(route) {
    const url = route.request().url()
    if (!libraries.has(url)) libraries.set(url, fetch_offsite(route))
    const response = await libraries.get(url)
    if (!response) libraries.delete(url)
    return response ? route.fulfill(response) : route.abort()
}

async function run_worker(queue) {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } })
    await page.route('https://cdn.jsdelivr.net/**', serve_library)
    let page_errors = []
    page.on('pageerror', (error) => page_errors.push(error.message))

    await page.goto(`${base_url}iframe.html`, { waitUntil: 'domcontentloaded' })
    await page.waitForFunction(() => window.__STORYBOOK_ADDONS_CHANNEL__ && window.__STORYBOOK_PREVIEW__, null, { timeout: 60_000 })

    for (let story = queue.shift(); story; story = queue.shift()) {
        page_errors = []
        let outcome
        try {
            outcome = await page.evaluate(({ id, timeout }) => new Promise((resolve) => {
                const channel = window.__STORYBOOK_ADDONS_CHANNEL__
                const listeners = {}
                const finish = (result) => {
                    for (const [event, listener] of Object.entries(listeners))
                        channel.off(event, listener)
                    clearTimeout(timer)
                    resolve(result)
                }
                const on = (event, listener) => {
                    listeners[event] = listener
                    channel.on(event, listener)
                }
                const timer = setTimeout(() => finish({ status: 'timeout' }), timeout)

                on('storyErrored', (error) => finish({ status: 'error', message: `${error?.title ?? ''} ${error?.description ?? ''}`.trim() }))
                on('storyThrewException', (error) => finish({ status: 'error', message: error?.message ?? String(error) }))
                on('playFunctionThrewException', (error) => finish({ status: 'play', message: error?.message ?? String(error) }))
                on('storyMissing', () => finish({ status: 'error', message: 'story missing' }))
                on('storyFinished', (event) => {
                    if (event?.storyId !== id)
                        return
                    const a11y = (event.reporters ?? []).find((report) => report.type === 'a11y')
                    const violations = (a11y?.result?.violations ?? []).map((violation) => ({
                        id: violation.id,
                        impact: violation.impact,
                        nodes: violation.nodes?.length ?? 0,
                    }))
                    finish({
                        status: event.status === 'error' ? 'play' : 'ok',
                        message: event.status === 'error' ? 'story finished with errors' : undefined,
                        violations,
                    })
                })

                channel.emit('setCurrentStory', { storyId: id, viewMode: 'story' })
            }), { id: story.id, timeout: STORY_TIMEOUT })
        } catch (error) {
            outcome = { status: 'error', message: error.message }
        }

        // An uncaught error in the story's own scripts fails it too.
        if (outcome.status === 'ok' && page_errors.length)
            outcome = { ...outcome, status: 'error', message: page_errors.join(' | ') }

        results.push({ story, ...outcome })
        const mark = outcome.status === 'ok' ? '✓' : '✗'
        const a11y = outcome.violations?.length ? `  (a11y: ${outcome.violations.map((v) => v.id).join(', ')})` : ''
        console.log(`${mark} ${story.title} › ${story.name}${outcome.message ? ` — ${outcome.message}` : ''}${a11y}`)
    }
    await page.close()
}

const queue = [...stories]
await Promise.all(Array.from({ length: Math.min(WORKERS, stories.length) }, () => run_worker(queue)))
if (retry)
    results = await replay_failed(results, async (failed) => {
        results = []
        await run_worker(failed)
        return results
    })
await browser.close()

const failed = results.filter((result) => result.status !== 'ok')
const with_violations = results.filter((result) => result.violations?.length)
const rule_counts = {}
for (const result of with_violations)
    for (const violation of result.violations)
        rule_counts[violation.id] = (rule_counts[violation.id] ?? 0) + 1

console.log(`\n${results.length - failed.length}/${results.length} stories passed in the browser.`)
if (with_violations.length) {
    console.log(`${with_violations.length} stories have accessibility violations:`)
    for (const [rule, count] of Object.entries(rule_counts).sort((a, b) => b[1] - a[1]))
        console.log(`  ${rule}: ${count}`)
}

// Last, and without the page's HTML that a failed expect() prints.
for (const { story, message } of failed)
    console.log(`\n✗ ${story.title} › ${story.name} (${story.importPath})\n${(message ?? 'timed out').split('\n<html')[0].split('\n').slice(0, 12).join('\n')}`)

process.exit(failed.length || (a11y_strict && with_violations.length) ? 1 : 0)

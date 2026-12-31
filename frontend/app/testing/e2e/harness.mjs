// What an e2e spec imports: `test()` to register a test, and the `visit`
// fixture each test receives, which opens a page as a persona and records
// everything that went wrong on it.
//
//     import { test, assert } from '../harness.mjs'
//
//     test('member sees the live fleet', async ({ visit }) => {
//         const { page } = await visit('member', '/fleets/upcoming/123')
//         assert.match(await page.textContent('main'), /Whelp fleet/)
//     })
//
// A test fails when its body throws, and also when the pages it visited
// logged a console error, threw, got an htmx error, fetched the same partial
// twice or got a 5xx from the site, unless the test calls `allow()` for it.

import assert from 'node:assert/strict'
import { fetch_offsite } from '../helpers/browser.mjs'
import { refused_hint } from './report.mjs'

export { assert }

export const WIDTHS = {
    desktop: { width: 1280, height: 900 },
    phone: { width: 390, height: 844 },
}

const registry = []
let current_file = ''

/** Register a test in the spec file being loaded. */
export function test(title, body, options = {}) {
    registry.push({ file: current_file, title, body, ...options })
}

export function _load_into(file) {
    current_file = file
}

export function _registered() {
    return registry
}

// Runs before any page script: records htmx errors and partial requests.
function page_probe() {
    window.__e2e = { htmx_errors: [], partial_gets: [] }
    for (const name of ['htmx:responseError', 'htmx:sendError', 'htmx:swapError', 'htmx:targetError', 'htmx:onLoadError']) {
        document.addEventListener(name, (event) => {
            const detail = event.detail || {}
            window.__e2e.htmx_errors.push(
                `${name} ${detail.pathInfo?.requestPath ?? detail.requestConfig?.path ?? ''} ${detail.xhr?.status ?? ''}`.trim(),
            )
        })
    }
}

/**
 * The seeded deployment (Assah) brings a card to every member's page. Start as
 * a pilot who has closed it; the value is DeploymentUpdate.astro's `key` for
 * that one location.
 */
function open_deployment_update() {
    try { localStorage.getItem('deployment_update_opened') ?? localStorage.setItem('deployment_update_opened', '[":60015176"]') } catch {}
}

const LOCAL_HOSTS = new Set(['127.0.0.1', 'localhost'])

function is_local(url) {
    try {
        return LOCAL_HOSTS.has(new URL(url).hostname)
    } catch {
        return true // data:, about:
    }
}

// The site loads htmx, Alpine and other libraries from CDNs, so scripts,
// styles and fonts from other hosts load (fetched once per run and served
// from memory after that). Everything else off-site (images, the EVE image
// server, ESI, analytics) is refused, so pages render the same in CI.
const OFFSITE_KINDS = new Set(['script', 'stylesheet', 'font'])
const offsite_cache = new Map()

async function serve_offsite(route) {
    const request = route.request()
    const url = request.url()
    if (is_local(url)) return route.continue()
    if (!OFFSITE_KINDS.has(request.resourceType()) || request.method() !== 'GET') return route.abort()
    let cached = offsite_cache.get(url)
    if (!cached) {
        // A failure is never cached: a CDN blip would otherwise strip that
        // script (htmx) from every later page of the run.
        cached = fetch_offsite(route)
        offsite_cache.set(url, cached)
    }
    const response = await cached
    if (!response) offsite_cache.delete(url)
    return response ? route.fulfill(response) : route.abort()
}

/**
 * Load one page so the CDN libraries are in the cache before the first test
 * (a cold fetch makes the first page race its own scripts).
 */
export async function warm_up(browser, stack) {
    const context = await browser.newContext({ baseURL: stack.base_url })
    await context.route('**/*', serve_offsite)
    const page = await context.newPage()
    await page.goto('/', { waitUntil: 'networkidle', timeout: 240_000 }).catch(() => {})
    await context.close()
}

function hold_covers_still() {
    const still = new CSSStyleSheet()
    still.replaceSync('.viewport-cover__art { animation: none !important }')
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, still]
}

/**
 * The fixture a test body receives. `visit(persona, path, options)` opens
 * the page and resolves to { page, response, problems }.
 */
export function make_fixture({ browser, stack, shots_dir, shoot }) {
    const contexts = []
    const problems = []
    const allowed = []

    // `token_fix`: let the "Your tokens need updating" dialog open. The seeded
    // pilots' characters have no token, so without the snooze cookie it would
    // cover every page; only its own test turns it on.
    //
    // `cover_drift`: let the picture behind the page drift. Chromium draws it
    // without a GPU here, which made desktop tests up to 70% slower.
    async function visit(persona, path, { width = 'desktop', expect_status, token_fix = false, cover_drift = false } = {}) {
        const context = await browser.newContext({ viewport: WIDTHS[width], baseURL: stack.base_url })
        contexts.push(context)
        if (persona !== 'anonymous') {
            const who = stack.personas[persona]
            if (!who) throw new Error(`No persona "${persona}". Personas: anonymous, ${Object.keys(stack.personas).join(', ')}.`)
            await context.addCookies([{ name: 'auth_token', value: who.token, url: stack.base_url }])
            if (!token_fix) await context.addCookies([{ name: 'token_fix_snoozed', value: '1', url: stack.base_url }])
        }
        await context.route('**/*', serve_offsite)
        await context.addInitScript(page_probe)
        await context.addInitScript(open_deployment_update)
        if (!cover_drift) await context.addInitScript(hold_covers_still)

        const page = await context.newPage()
        const page_url = new URL(path, stack.base_url).href
        const label = `${persona} ${path} @${width}`
        const gets = new Map()
        page.on('console', (message) => {
            if (message.type() !== 'error') return
            const where = message.location()?.url ?? ''
            const text = message.text()
            // Refused off-site requests, not site errors.
            if (text.startsWith('Failed to load resource') && !is_local(where)) return
            // The page itself answering with the status the test expects.
            if (expect_status && (where === page_url || where === page.url()) && text.includes(`status of ${expect_status} `)) return
            if (text.includes('net::ERR_FAILED') || text.includes('net::ERR_NETWORK_CHANGED')) return
            problems.push(`${label}: console error: ${text}`)
        })
        page.on('pageerror', (error) => problems.push(`${label}: uncaught ${error.name}: ${error.message}`))
        page.on('request', (request) => {
            const url = request.url()
            // A report-only Content-Security-Policy violation (helpers/csp.ts):
            // Chromium logs most of them below error level, so catch the report.
            if (request.method() === 'POST' && is_local(url) && new URL(url).pathname === '/api/csp-report') {
                problems.push(`${label}: Content-Security-Policy would block: ${(request.postData() ?? '').slice(0, 300)}`)
                return
            }
            if (request.method() !== 'GET' || !is_local(url) || !new URL(url).pathname.startsWith('/partials/')) return
            gets.set(url, (gets.get(url) ?? 0) + 1)
        })
        page.on('response', (response) => {
            if (response.status() >= 500 && is_local(response.url())) {
                problems.push(`${label}: HTTP ${response.status()} from ${new URL(response.url()).pathname}`)
            }
        })

        const response = await page.goto(path, { waitUntil: 'networkidle', timeout: 120_000 })
        const status = response?.status() ?? 0
        // A component that throws after the page started streaming leaves a
        // 200 with half a document: say so, rather than the script errors
        // that follow from the missing footer.
        if (response && (response.headers()['content-type'] ?? '').includes('text/html')) {
            const html = await response.text().catch(() => '')
            if (html && !/<\/html>/i.test(html)) {
                problems.push(`${label}: the page stopped mid-render (no </html>): a component threw while streaming; see the website log`)
            }
        }
        if (expect_status !== undefined && status !== expect_status) {
            const hint = status === 403 ? refused_hint(persona, stack.personas_file) : ''
            problems.push(`${label}: expected HTTP ${expect_status}, got ${status} (${page.url()})${hint}`)
        } else if (expect_status === undefined && status >= 400) {
            problems.push(`${label}: HTTP ${status}${status === 403 ? refused_hint(persona, stack.personas_file) : ''}`)
        }
        // Partials that load with the page (LazyPartial, hx-trigger="load")
        // stay aria-busy until their request ends: wait for them, so their
        // errors and double fetches are caught and the page is complete.
        const pending = () =>
            [...document.querySelectorAll('[hx-get][aria-busy="true"]')]
                .filter((el) => (el.getAttribute('hx-trigger') || 'load').trim().startsWith('load'))
                .map((el) => el.getAttribute('hx-get'))
        try {
            await page.waitForFunction((source) => !new Function(`return (${source})()`)().length, pending.toString(), {
                timeout: 90_000,
            })
            await page.waitForLoadState('networkidle')
        } catch {
            const left = await page.evaluate((source) => new Function(`return (${source})()`)(), pending.toString()).catch(() => [])
            problems.push(`${label}: partials never finished loading: ${left.join(', ')}`)
        }
        const probe = await page.evaluate(() => window.__e2e).catch(() => null)
        for (const error of probe?.htmx_errors ?? []) problems.push(`${label}: ${error}`)
        for (const [url, count] of gets) {
            if (count > 1) problems.push(`${label}: fetched ${new URL(url).pathname} ${count} times`)
        }
        if (shoot && shots_dir) {
            const name = `${persona}${path.replace(/[^a-z0-9]+/gi, '_')}_${width}.png`
            await page.screenshot({ path: `${shots_dir}/${name}`, fullPage: false }).catch(() => {})
        }
        return { page, response, status, problems }
    }

    /** Let a known problem through: a substring or a RegExp of its text. */
    function allow(pattern) {
        allowed.push(pattern)
    }

    function remaining() {
        return problems.filter(
            (problem) => !allowed.some((pattern) => (pattern instanceof RegExp ? pattern.test(problem) : problem.includes(pattern))),
        )
    }

    async function close() {
        await Promise.all(contexts.map((context) => context.close().catch(() => {})))
    }

    return { fixture: { visit, allow, stack }, remaining, close }
}

// Chromium and the CDN libraries for the browser tests (testing/e2e/ and
// rust/browser_test.mjs), on a machine that can't download either: a cloud
// container has a Chromium of its own and refuses cdn.jsdelivr.net.

import { execFile } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { promisify } from 'node:util'

const run = promisify(execFile)

/** Where a container keeps a Chromium that isn't the one Playwright pins. */
export function installed_chromium(browsers_path = process.env.PLAYWRIGHT_BROWSERS_PATH) {
    const path = browsers_path ? join(browsers_path, 'chromium') : ''
    return path && existsSync(path) ? path : undefined
}

/** Playwright's own Chromium, or the machine's when that isn't installed. */
export async function launch_chromium(chromium, fallback = installed_chromium()) {
    try {
        return await chromium.launch()
    } catch (error) {
        if (!fallback || !/Executable doesn't exist/.test(error.message)) throw error
        return chromium.launch({ executablePath: fallback })
    }
}

/** A jsDelivr URL as { spec: 'name@1.2.3', file }, or null for any other. */
export function parse_cdn_url(url) {
    const { hostname, pathname } = new URL(url)
    if (hostname !== 'cdn.jsdelivr.net') return null
    const match = /^\/npm\/((?:@[\w.-]+\/)?[\w.-]+@\d+\.\d+\.\d+[\w.+-]*)\/([^?#]+)$/.exec(decodeURIComponent(pathname))
    if (!match || match[2].split('/').includes('..')) return null
    return { spec: match[1], file: match[2] }
}

const CACHE = join(homedir(), '.cache', 'minmatar-cdn')
const unpacking = new Map()

/** Download `spec` from the npm registry, once per machine; its folder. */
async function unpack(spec, cache) {
    const target = join(cache, ...spec.split('/'))
    if (existsSync(target)) return target
    mkdirSync(join(target, '..'), { recursive: true })
    const temp = mkdtempSync(join(cache, 'tmp-'))
    try {
        const { stdout } = await run('npm', ['pack', spec, '--silent', '--pack-destination', temp], { cwd: temp })
        await run('tar', ['-xzf', join(temp, stdout.trim().split('\n').pop()), '-C', temp])
        // Another run may have put it there first.
        if (!existsSync(target)) renameSync(join(temp, 'package'), target)
    } finally {
        rmSync(temp, { recursive: true, force: true })
    }
    return target
}

/**
 * A CDN file from the npm package jsDelivr serves it from, as a response for
 * `route.fulfill`, or null. jsDelivr minifies files a package ships without
 * a .min version, so the plain file stands in for those.
 */
export async function npm_copy(url, cache = CACHE) {
    const wanted = parse_cdn_url(url)
    if (!wanted) return null
    const key = join(cache, wanted.spec)
    if (!unpacking.has(key)) unpacking.set(key, unpack(wanted.spec, cache))
    const folder = await unpacking.get(key).catch(() => null)
    if (!folder) {
        unpacking.delete(key)
        return null
    }
    const path = [wanted.file, wanted.file.replace('.min.', '.')].map((file) => join(folder, file)).find(existsSync)
    if (!path) return null
    return {
        status: 200,
        headers: {
            'access-control-allow-origin': '*',
            'content-type': path.endsWith('.css') ? 'text/css' : 'text/javascript',
        },
        body: readFileSync(path),
    }
}

/** Two stalled tries and npm fit in the 30s a page has to load. */
const OFFSITE_TIMEOUT_MS = 8000

/**
 * A route handler's response for an off-site file: from the network, with one
 * retry, else from npm. Null when neither has it.
 */
export async function fetch_offsite(route, copy = npm_copy) {
    const fetch_once = () => route
        .fetch({ timeout: OFFSITE_TIMEOUT_MS })
        .then(async (response) => response.status() >= 500 ? null : ({ status: response.status(), headers: response.headers(), body: await response.body() }))
        .catch(() => null)
    return (await fetch_once()) ?? (await fetch_once()) ?? (await copy(route.request().url()))
}

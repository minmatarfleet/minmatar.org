// Rust (/rust) shares the website's origin, so it only takes messages from,
// and only shares a window group with, pages on that origin.
import { afterAll, beforeAll, describe, expect, test, vi } from 'vitest'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { createServer, get, type Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { getRequestListener } from '@hono/node-server'
import { create_rust_app } from '../../rust/server.mjs'

const APP = resolve(__dirname, '../..')
const SITE = 'https://my.minmatar.org'

/** The page's message guard, run against a stand-in window. */
function load_guard(file: string) {
    const html = readFileSync(resolve(APP, '.storybook', file), 'utf8')
    const script = /<script data-same-origin-messages>([\s\S]*?)<\/script>/.exec(html)
    expect(script, `${file} has no message guard`).not.toBeNull()
    expect(html.indexOf('<script'), 'the guard is the first script').toBe(script!.index)
    const listeners: { type: string, listener: (event: unknown) => void, capture: unknown }[] = []
    new Function('window', script![1])({
        location: { origin: SITE },
        addEventListener: (type: string, listener: (event: unknown) => void, capture: unknown) => listeners.push({ type, listener, capture }),
    })
    return listeners
}

function is_stopped(file: string, origin: string) {
    const [{ type, listener, capture }] = load_guard(file)
    expect([type, capture]).toEqual(['message', true])
    const stopImmediatePropagation = vi.fn()
    listener({ origin, stopImmediatePropagation })
    return stopImmediatePropagation.mock.calls.length > 0
}

const OTHER_ORIGINS = ['https://example.com', 'http://my.minmatar.org', 'https://my.minmatar.org.example.com', 'https://api.minmatar.org', 'null', '']

describe('messages', () => {
    test('to the preview from another origin are dropped', () => {
        for (const origin of OTHER_ORIGINS)
            expect(is_stopped('preview-head.html', origin), origin).toBe(true)
    })

    test('to the library page from another origin are dropped', () => {
        for (const origin of OTHER_ORIGINS)
            expect(is_stopped('manager-head.html', origin), origin).toBe(true)
    })

    test('from the same origin go through', () => {
        expect(is_stopped('preview-head.html', SITE)).toBe(false)
        expect(is_stopped('manager-head.html', SITE)).toBe(false)
    })
})

describe('response headers', () => {
    let server: Server
    let static_root: string

    afterAll(() => {
        server.close()
        rmSync(static_root, { recursive: true })
    })

    beforeAll(async () => {
        static_root = mkdtempSync(join(tmpdir(), 'rust-static-'))
        writeFileSync(join(static_root, 'iframe.html'), '<p>preview</p>')
        writeFileSync(join(static_root, 'index.html'), '<p>library</p>')
        const { app } = create_rust_app({
            static_root,
            render_handler: async (_request: unknown, response: { writeHead: (status: number, headers: object) => void, end: (body: string) => void }) => {
                response.writeHead(200, { 'content-type': 'text/html' })
                response.end('<b>story</b>')
            },
        })
        server = createServer(getRequestListener(app.fetch))
        await new Promise<void>((done) => server.listen(0, '127.0.0.1', done))
    })

    function headers_of(path: string) {
        const { port } = server.address() as AddressInfo
        return new Promise<{ status?: number, headers: Record<string, unknown> }>((done, fail) => {
            get({ host: '127.0.0.1', port, path }, (response) => {
                response.resume()
                done({ status: response.statusCode, headers: response.headers })
            }).on('error', fail)
        })
    }

    test('isolate every response from other origins', async () => {
        for (const [path, status] of [
            ['/rust', 301],
            ['/rust/', 200],
            ['/rust/iframe.html', 200],
            ['/rust/api/render', 200],
            ['/rust/missing', 404],
        ] as const) {
            const response = await headers_of(path)
            expect(response.status, path).toBe(status)
            expect(response.headers['cross-origin-opener-policy'], path).toBe('same-origin')
            expect(response.headers['content-security-policy'], path).toBe("frame-ancestors 'self'")
        }
    })
})

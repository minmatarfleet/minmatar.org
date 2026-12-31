// Serves Rust, the component library, at /rust in production.
//
//   /rust/              the static Storybook UI (storybook-server/client/)
//   /rust/api/render    the @storybook-astro render server (storybook-server/server/),
//                       which renders each story's Astro component to HTML
//   /rust/health        200 once a real component has rendered
//
// The render server is built from the stories, so it holds the components they
// use and nothing else: a request that names any other gets a 404.
//
// Run from frontend/app after `npm run rust:build`: `node rust/server.mjs`.
import { existsSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Hono } from 'hono'
import { serve } from '@hono/node-server'
import { serveStatic } from '@hono/node-server/serve-static'
import { RESPONSE_ALREADY_SENT } from '@hono/node-server/utils/response'
import { load_display_env } from './display_env.mjs'

const app_dir = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const server_dir = resolve(app_dir, process.env.RUST_SERVER_DIR ?? 'storybook-server')
const static_dir = resolve(server_dir, 'client')
const server_entry = resolve(server_dir, 'server/entry.mjs')

const BASE = '/rust'
const PORT = Number(process.env.PORT ?? 6007)
const HOST = process.env.HOST ?? '0.0.0.0'

// Sent with every response. The library runs in a window and frame group of
// its own: pages on other origins can neither embed it nor keep a handle on it.
export const ISOLATION_HEADERS = {
    'cross-origin-opener-policy': 'same-origin',
    'content-security-policy': "frame-ancestors 'self'",
}

/** `render_handler`: the render server's (request, response) handler. */
export function create_rust_app({ render_handler, static_root = static_dir }) {
    const app = new Hono()
    let healthy = false

    app.use('*', async (c, next) => {
        await next()
        // The render server has already sent its own response.
        if (c.res === RESPONSE_ALREADY_SENT)
            return
        for (const [name, value] of Object.entries(ISOLATION_HEADERS))
            c.res.headers.set(name, value)
    })

    app.get(BASE, (c) => c.redirect(`${BASE}/`, 301))

    app.get(`${BASE}/health`, (c) => healthy ? c.text('OK') : c.text('Starting', 503))

    // The render server's paths start at the root. The preview asks for one of
    // these two; the rest of the app it is built with stays out of reach.
    app.on(['GET', 'POST'], `${BASE}/api/render`, async (c) => {
        const { incoming, outgoing } = c.env
        incoming.url = '/api/render'
        for (const [name, value] of Object.entries(ISOLATION_HEADERS))
            outgoing.setHeader(name, value)
        await render_handler(incoming, outgoing)
        return RESPONSE_ALREADY_SENT
    })
    app.all(`${BASE}/api/*`, (c) => c.text('Not found', 404))

    app.use(`${BASE}/*`, async (c, next) => {
        await next()
        // Hashed bundles never change; the HTML and index.json must.
        if (c.res.status === 200) {
            const immutable = /\/(_astro|sb-manager|sb-addons|sb-common-assets)\//.test(c.req.path)
            c.res.headers.set('cache-control', immutable ? 'public, max-age=31536000, immutable' : 'no-cache')
        }
    })

    app.use(`${BASE}/*`, serveStatic({
        root: static_root,
        rewriteRequestPath: (path) => path.slice(BASE.length) || '/',
    }))

    // Production: frontend serves /images, /fonts and /js on the same origin
    // and edge sends only /rust here. Locally and in CI there is no frontend,
    // so RUST_SERVE_PUBLIC=1 serves the app's public/ for everything else.
    if (process.env.RUST_SERVE_PUBLIC === '1')
        app.use('*', serveStatic({ root: resolve(app_dir, 'public') }))

    app.notFound((c) => c.text('Not found', 404))

    return {
        app,
        mark_healthy() { healthy = true },
    }
}

// Renders one component, so /rust/health only turns green when Astro and the
// component tree work in this container. Button needs no props.
async function warm_up(port) {
    const component = resolve(app_dir, 'src/components/blocks/Button.astro')
    const response = await fetch(`http://127.0.0.1:${port}${BASE}/api/render`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ component, args: {}, slots: {} }),
    })
    const html = await response.text()
    if (!response.ok || !html.trim())
        throw new Error(`Warm-up render of ${component} failed (${response.status}): ${html.slice(0, 300)}`)
}

async function main() {
    if (!existsSync(server_entry))
        throw new Error('storybook-server/ is missing; run `npm run rust:build` first')
    // Date formats the components render with (rust/display.env), over the
    // build's dummy values.
    load_display_env()
    // Its own HTTP server stays off: this one passes requests on to it.
    process.env.ASTRO_NODE_AUTOSTART = 'disabled'
    const { handler } = await import(server_entry)

    const { app, mark_healthy } = create_rust_app({ render_handler: handler })

    await new Promise((started) => serve({ fetch: app.fetch, port: PORT, hostname: HOST }, started))
    console.log(`Rust on http://${HOST}:${PORT}${BASE}/`)

    const started = Date.now()
    await warm_up(PORT)
    mark_healthy()
    console.log(`Rust render server warm in ${Date.now() - started} ms`)
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
    main().catch((error) => {
        console.error(error)
        process.exit(1)
    })
}

// The smoke matrix: every page in ../routes.json, as every persona it
// lists, must answer with the expected status and render clean (no console
// errors, uncaught exceptions, htmx errors, double partial fetches or 5xx),
// plus one phone-width (390px) load per page.
//
// Test names: `GET /fleets/ as member` and `GET /fleets/ as member @390px`.
// Every test only loads a page, so they are `read_only`: with --concurrency
// the runner loads several at once (pool.mjs).

import { readFileSync } from 'node:fs'

import { test } from '../harness.mjs'

const { routes } = JSON.parse(readFileSync(new URL('../routes.json', import.meta.url), 'utf8'))

for (const route of routes) {
    for (const [persona, status] of Object.entries(route.expect)) {
        test(
            `GET ${route.path} as ${persona}`,
            async ({ visit }) => {
                await visit(persona, route.path, { expect_status: status })
            },
            { needs_sde: Boolean(route.needs_sde), read_only: true },
        )
    }
    const phone = route.phone ?? (route.expect.member === 200 ? 'member' : Object.keys(route.expect)[0])
    test(
        `GET ${route.path} as ${phone} @390px`,
        async ({ visit }) => {
            await visit(phone, route.path, { width: 'phone', expect_status: route.expect[phone] })
        },
        { needs_sde: Boolean(route.needs_sde), read_only: true },
    )
}

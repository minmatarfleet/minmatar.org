// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the pages read auth_token from it.)
//
// The fleet pages show Schedule fleet to anyone who may schedule one: alliance
// fleets, a tribe group's, or a campaign's.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Upcoming from '@/pages/fleets/upcoming.astro'
import History from '@/pages/fleets/history.astro'
import Commanders from '@/pages/fleets/commanders.astro'
import PastFleet from '@/pages/fleets/history/[fleet_id].astro'
import { clear_gates_cache } from '@helpers/gates'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'pilot', is_superuser: false }).encode()}`

let permissions: string[] = []
let groups: unknown[] | 'fail' = []
let campaigns: unknown[] | 'fail' = []
let requested: string[] = []
let fleet_status = 502

beforeEach(() => {
    permissions = ['fleets.view_evefleet']
    groups = []
    campaigns = []
    requested = []
    fleet_status = 502
    clear_gates_cache()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        requested.push(path)
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        const lookup = (value: unknown[] | 'fail') => value === 'fail' ? json({ detail: 'down' }, 502) : json(value)
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions }, gate_source: 'legacy', led_corporations: [] })
        if (path.endsWith('/publishable-groups')) return lookup(groups)
        if (path === '/api/fleets/campaign-hosts') return lookup(campaigns)
        // The past fleet itself fails to load; the header buttons don't depend on it.
        if (path === '/api/fleets/7') return json({ detail: 'Not found' }, fleet_status)
        if (path.startsWith('/api/fleets')) return json([])
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, url: string, params: Record<string, string> = {}) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(component, {
        request: new Request(url, { headers: { cookie: AUTH } }),
        params,
    })
    return response.text()
}

const shows_button = (html: string) => html.includes('href="/fleets/add/"')

const PAGES: [string, () => Promise<string>][] = [
    ['upcoming', () => render(Upcoming, 'http://localhost:4321/fleets/upcoming/')],
    ['history', () => render(History, 'http://localhost:4321/fleets/history/')],
    ['commanders', () => render(Commanders, 'http://localhost:4321/fleets/commanders/')],
    ['a past fleet', () => render(PastFleet, 'http://localhost:4321/fleets/history/7/', { fleet_id: '7' })],
]

describe.each(PAGES)('Schedule fleet on %s', (_name, page) => {
    test('shows for a tribe group scheduler', async () => {
        groups = [{ id: 3 }]
        expect(shows_button(await page())).toBe(true)
    })

    test('shows for a campaign FC', async () => {
        campaigns = [{ id: 4 }]
        expect(shows_button(await page())).toBe(true)
    })

    test('is absent for a pilot who may schedule nothing', async () => {
        expect(shows_button(await page())).toBe(false)
    })

    test('shows for an alliance FC without further lookups', async () => {
        permissions.push('fleets.add_evefleet')
        expect(shows_button(await page())).toBe(true)
        expect(requested.filter((path) => path.endsWith('/publishable-groups') || path.endsWith('/campaign-hosts'))).toEqual([])
    })
})

test('one lookup failing still shows the button from the other', async () => {
    groups = 'fail'
    campaigns = [{ id: 4 }]
    expect(shows_button(await PAGES[0][1]())).toBe(true)
})

test('a tribe group scheduler gets no flash form', async () => {
    groups = [{ id: 3 }]
    await PAGES[0][1]()
    expect(requested).not.toContain('/api/fleets/audiences')
})

test('a past fleet the API hides is a 404, not an endless retry', async () => {
    fleet_status = 404
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(PastFleet, {
        request: new Request('http://localhost:4321/fleets/history/7/', { headers: { cookie: AUTH } }),
        params: { fleet_id: '7' },
    })
    expect(response.status).toBe(404)
})

describe.each([
    ['history', PAGES[1][1], '/api/fleets/v3'],
    ['commanders', PAGES[2][1], '/api/fleets/commanders'],
])('%s', (_name, page, own_load) => {
    test('loads its list without waiting for the scheduling lookups', async () => {
        const respond = globalThis.fetch
        let started_early = false
        vi.stubGlobal('fetch', vi.fn(async (input: string) => {
            if (String(input).includes('publishable-groups')) {
                // Held back a moment: the page's own load must already be on its way.
                await new Promise((resolve) => setTimeout(resolve, 100))
                started_early = requested.some((path) => path.startsWith(own_load))
            }
            return respond(input)
        }))
        await page()
        expect(requested.some((path) => path.startsWith(own_load))).toBe(true)
        expect(started_early).toBe(true)
    })
})

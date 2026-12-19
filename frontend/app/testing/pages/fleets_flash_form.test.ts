// @vitest-environment node
// A flash form starts a fleet and pings the alliance: a link alone must not do it, only a POST.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

vi.mock('@helpers/notifications', () => ({ send_active_fleet_notification: vi.fn() }))

import Page from '@/pages/fleets/flash_form.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'fc', is_superuser: true }).encode()}`

let requested: { method: string, path: string }[] = []

beforeEach(() => {
    requested = []
    vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        requested.push({ method: init?.method ?? 'GET', path })
        const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 })
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: [], is_superuser: true }, gate_source: 'legacy', led_corporations: [] })
        if (path === '/api/fleets' || path === '/api/fleets/') return json({ id: 77 })
        return json(true)
    }))
})

afterEach(() => vi.unstubAllGlobals())

async function render(method: string) {
    const container = await AstroContainer.create()
    return container.renderToResponse(Page, {
        request: new Request('http://localhost:4321/fleets/flash_form?audience=3', { method, headers: { cookie: AUTH } }),
    })
}

const created_fleets = () => requested.filter((r) => r.method === 'POST' && r.path.startsWith('/api/fleets'))

test('a GET only asks for confirmation and creates nothing', async () => {
    const response = await render('GET')

    expect(response.status).toBe(200)
    expect(await response.text()).toContain('method="POST"')
    expect(created_fleets()).toEqual([])
})

test('a POST creates the fleet and sends the pilot to it', async () => {
    const response = await render('POST')

    expect(response.status).toBe(303)
    expect(response.headers.get('location')).toContain('/fleets/upcoming/77')
    expect(created_fleets().length).toBeGreaterThan(0)
})

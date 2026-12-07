// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// Only one deployment runs at a time (owner decision 2026-12-07). When the API
// refuses a second one, the Settings tab's result line says which deployment is
// active instead of "Saved".
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Partial from '@/pages/partials/structure_settings_component.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'lead' }).encode()}`
const REFUSAL = 'Huola FOB is already the deployment, and only one runs at a time. Turn off Deployment on Huola FOB first.'

let sent: Record<string, unknown> | null = null

beforeEach(() => {
    sent = null
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname

        if (path === '/api/structures/locations/60003760' && init?.method === 'PATCH') {
            sent = JSON.parse(String(init.body))
            return new Response(JSON.stringify({ detail: REFUSAL }), { status: 409 })
        }
        return new Response('{}', { status: 404 })
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

test('a refused second deployment shows the API message naming the active one', async () => {
    const form = new URLSearchParams({ short_name: 'Jita', audience: 'public', deployment_active: 'on' })
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Partial, {
        request: new Request('http://localhost/partials/structure_settings_component?id=60003760', {
            method: 'POST',
            headers: { cookie: AUTH, 'content-type': 'application/x-www-form-urlencoded' },
            body: form.toString(),
        }),
    })
    const html = await response.text()

    expect(sent?.deployment_active).toBe(true)
    expect(html).toContain('role="alert"')
    expect(html).toContain('Huola FOB is already the deployment')
    expect(html).not.toContain('manage-saved')
})

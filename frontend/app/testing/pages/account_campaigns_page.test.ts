// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// /account/campaigns/ had a "Campaigns" button floating alone in the header
// corner (#3418). The link to the campaigns now sits in the lead text.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Page from '@/pages/account/campaigns.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'pilot', is_superuser: true }).encode()}`

beforeEach(() => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        if (path === '/api/campaigns' || path === '/api/campaigns/')
            return json([])
        if (path.startsWith('/api/campaigns/readiness'))
            return json({ characters: [], tracked: 0, total: 0 })
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

test('the campaigns link sits in the lead text, not alone in the header', async () => {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        request: new Request('http://localhost/account/campaigns/', { headers: { cookie: AUTH } }),
    })
    const html = await response.text()

    expect(response.status).toBe(200)
    expect(html).toMatch(/whether it can count\.\s*<a class="\[ underline \]" href="\/campaigns\/">See the campaigns\.<\/a>/)
    // The old header button was a small transparent Button to /campaigns/.
    expect(html).not.toMatch(/<a[^>]*class="[^"]*button[^"]*"[^>]*href="\/campaigns\/"/)
    expect(html).not.toMatch(/<a[^>]*href="\/campaigns\/"[^>]*class="[^"]*button/)
})

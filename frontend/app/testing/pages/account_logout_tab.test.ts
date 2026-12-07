// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// On phones the page actions become the sticky bottom bar, and on /account/
// that bar was "Logout" (#3418). Logout now sits in the Account tab.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

vi.mock('@helpers/fetching/characters', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/characters')>()),
    get_account_characters: async () => ({ characters: [] }),
}))

import Page from '@/pages/account.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`

beforeEach(() => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render_page() {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        request: new Request('http://localhost/account/', { headers: { cookie: AUTH } }),
    })
    return response.text()
}

test('logout is in the Account tab, not the page actions', async () => {
    const html = await render_page()
    const panel_start = html.indexOf('id="account-panel-account"')
    const account_panel = html.slice(panel_start)

    expect(panel_start).toBeGreaterThan(0)
    // Nothing before the Account panel (the masthead's page actions included) links to logout.
    expect(html.slice(0, panel_start)).not.toContain('/auth/logout/')
    expect(html.match(/href="\/auth\/logout\/"/g)?.length).toBe(1)
    expect(account_panel).toContain('href="/auth/logout/"')
    expect(account_panel).toContain('Sign out of this browser.')
})

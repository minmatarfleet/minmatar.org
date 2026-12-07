// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// /account/tags/<character_id>/ is opened from the account page (#3418): the
// breadcrumb names the character instead of its raw id, and the way back is
// Account, not the Learning centre.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const get_tags_summary = vi.fn()
vi.mock('@helpers/fetching/characters', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/characters')>()),
    get_tags_summary: (...args: unknown[]) => get_tags_summary(...args),
}))
const get_tags = vi.fn()
vi.mock('@helpers/api.minmatar.org/characters', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/characters')>()),
    get_tags: (...args: unknown[]) => get_tags(...args),
}))

import Page from '@/pages/account/tags/[character_id].astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`

beforeEach(() => {
    get_tags_summary.mockReset()
    get_tags.mockReset()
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
        params: { character_id: '2117' },
        request: new Request('http://localhost/account/tags/2117/', { headers: { cookie: AUTH } }),
    })
    return response.text()
}

test('the character roles breadcrumb names the character, not its id', async () => {
    get_tags_summary.mockResolvedValue([{ character_id: 2117, character_name: 'Sneak Scurry', tags: [] }])
    get_tags.mockResolvedValue([])

    const html = await render_page()
    const breadcrumbs = html.slice(html.indexOf('breadcrumb'))

    expect(breadcrumbs).toContain('Sneak Scurry')
    expect(html).not.toContain('#2117')
})

test('the character roles page links back to the account page, not Learning', async () => {
    get_tags_summary.mockResolvedValue([{ character_id: 2117, character_name: 'Sneak Scurry', tags: [] }])
    get_tags.mockResolvedValue([])

    const html = await render_page()

    expect(html).toContain('Back to account')
    expect(html).toContain("leave('/account/')")
    expect(html).not.toContain('Back to Learning')
})

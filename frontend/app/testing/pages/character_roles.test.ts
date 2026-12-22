// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Page from '@/pages/account/tags/index.astro'
import OldPage from '@/pages/account/tags/[character_id].astro'
import Partial from '@/pages/partials/character_roles_component.astro'
import { characters_with_roles, new_character, role_tags } from '../../rust/fixtures/features/account'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`
const calls: { method: string; path: string; body?: unknown }[] = []
let failing = false
let unreadable = false

beforeEach(() => {
    calls.length = 0
    failing = false
    unreadable = false
    for (const level of ['log', 'warn', 'error'] as const) vi.spyOn(console, level).mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string, init: RequestInit = {}) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        const method = init.method ?? 'GET'
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        if (path.startsWith('/api/eveonline/characters')) {
            calls.push({ method, path, body: init.body ? JSON.parse(String(init.body)) : undefined })
            if (failing) return json({ detail: 'down' }, 500)
        }
        if (path === '/api/eveonline/characters/roles') return json([...characters_with_roles, new_character])
        if (path === '/api/eveonline/characters/tags') return json(role_tags)
        if (method === 'GET' && path === '/api/eveonline/characters/123457/tags')
            return unreadable ? json({}, 500) : json(role_tags.slice(1, 4))
        return method === 'GET' ? json({}, 404) : json(null)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, path: string, init: RequestInit = {}, cookie = AUTH, params = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        params,
        partial: component === Partial,
        request: new Request(`http://localhost${path}`, { ...init, headers: { cookie } }),
    })
}

const click = (fields: Record<string, string>, cookie = AUTH) => render(
    Partial, '/partials/character_roles_component/', { method: 'POST', body: new URLSearchParams(fields) }, cookie,
)

describe('character roles page', () => {
    test('shows every character with two API calls, however many there are', async () => {
        const html = await (await render(Page, '/account/tags/')).text()
        for (const { character_name } of [...characters_with_roles, new_character]) expect(html).toContain(character_name)
        expect(calls.map(({ path }) => path).sort()).toEqual([
            '/api/eveonline/characters/roles', '/api/eveonline/characters/tags',
        ])
    })

    test('sends a visitor who is not signed in to log in', async () => {
        expect((await render(Page, '/account/tags/', {}, '')).status).toBe(302)
    })

    test('an API failure shows the error, not an empty grid', async () => {
        failing = true
        const html = await (await render(Page, '/account/tags/')).text()
        expect(html).toContain('Error fetching character roles')
        expect(html).not.toContain('No characters yet')
    })

    test('an old link redirects to the grid with that character open', async () => {
        const response = await render(OldPage, '/account/tags/123457/', {}, AUTH, { character_id: '123457' })
        expect(response.status).toBe(301)
        expect(response.headers.get('location')).toBe('/account/tags/?character_id=123457')
        const junk = await render(OldPage, '/account/tags/nope/', {}, AUTH, { character_id: 'nope' })
        expect(junk.headers.get('location')).toBe('/account/tags/')
    })
})

describe('saving one click', () => {
    test('a tick adds that role only', async () => {
        const response = await click({ character_id: '123457', role_id: '4', selected: '4' })
        expect(response.status).toBe(204)
        expect(calls[0]).toEqual({ method: 'POST', path: '/api/eveonline/characters/123457/tags', body: [4] })
        // The answer carries every role the character has now.
        expect(JSON.parse(response.headers.get('HX-Trigger') ?? '')).toEqual({
            'character-roles-saved': { role_id: 4, role_ids: [2, 3, 4] },
        })
    })

    test('a save whose roles cannot be read back is still a save', async () => {
        unreadable = true
        const response = await click({ character_id: '123457', role_id: '4', selected: '4' })
        expect(response.status).toBe(204)
        expect(JSON.parse(response.headers.get('HX-Trigger') ?? '')['character-roles-saved'].role_ids).toBeNull()
    })

    test('a cleared tick removes that role only', async () => {
        expect((await click({ character_id: '123457', role_id: '4' })).status).toBe(204)
        expect(calls[0]).toEqual({ method: 'DELETE', path: '/api/eveonline/characters/123457/tags/4', body: undefined })
    })

    test('a failed save answers with an error status', async () => {
        failing = true
        expect((await click({ character_id: '123457', role_id: '4', selected: '4' })).status).toBe(502)
    })

    test('refuses a click without a character, and one from nobody', async () => {
        expect((await click({ role_id: '4' })).status).toBe(400)
        expect((await click({ character_id: '123457', role_id: '4' }, '')).status).toBe(403)
        expect(calls).toEqual([])
    })
})

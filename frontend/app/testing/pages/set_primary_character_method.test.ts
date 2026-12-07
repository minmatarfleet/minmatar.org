// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// Changing the main is a write (PPL-2): a GET, from a link in Discord or an
// image in someone's Markdown, must not switch a pilot's main character.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Partial from '@/pages/partials/set_primary_character.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'pilot', is_superuser: false }).encode()}`
const URL_ = 'http://localhost:4321/partials/set_primary_character?id=2116116149&character_name=Alt'

let requests: { path: string, method: string }[] = []

beforeEach(() => {
    requests = []
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        requests.push({ path, method: init?.method ?? 'GET' })
        return new Response(JSON.stringify({}), { status: 200 })
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function send(method: string) {
    const container = await AstroContainer.create()
    return container.renderToResponse(Partial, { request: new Request(URL_, { method, headers: { cookie: AUTH } }) })
}

test('a GET does not change the main character', async () => {
    const response = await send('GET')

    expect(response.status).toBe(405)
    expect(response.headers.get('Allow')).toBe('POST')
    expect(requests).toEqual([])
})

test("the Set as main dialog's POST still changes it", async () => {
    const response = await send('POST')

    expect(response.status).toBe(200)
    expect(requests).toContainEqual({ path: '/api/eveonline/characters/primary', method: 'PUT' })
})

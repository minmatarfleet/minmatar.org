// The skill plan request carries who is asking and for which character.
import { afterEach, describe, expect, test, vi } from 'vitest'
import { get_fitting_skill_plan } from '@helpers/api.minmatar.org/ships'

afterEach(() => vi.unstubAllGlobals())

function stub_fetch() {
    const fetch_mock = vi.fn(async (_url: string | URL | Request, _init?: RequestInit) => new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } }))
    vi.stubGlobal('fetch', fetch_mock)
    return fetch_mock
}

describe('get_fitting_skill_plan', () => {
    test('asks for the picked character, signed in', async () => {
        const fetch_mock = stub_fetch()
        await get_fitting_skill_plan(21, 'secret', 7)
        const [url, init] = fetch_mock.mock.calls[0]
        expect(String(url)).toMatch(/\/api\/fittings\/21\/skill-plan\?character_id=7$/)
        expect(JSON.stringify([...new Headers(init?.headers).entries()])).toContain('secret')
    })

    test('signed out it asks for the plan alone', async () => {
        const fetch_mock = stub_fetch()
        await get_fitting_skill_plan(21)
        const [url, init] = fetch_mock.mock.calls[0]
        expect(String(url)).toMatch(/\/api\/fittings\/21\/skill-plan$/)
        expect(new Headers(init?.headers).has('authorization')).toBe(false)
    })
})

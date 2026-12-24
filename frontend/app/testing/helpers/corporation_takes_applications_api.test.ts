// @vitest-environment node
import { afterEach, expect, test, vi } from 'vitest'

import { set_corporation_takes_applications } from '@helpers/api.minmatar.org/corporations'

const answer = (body: unknown, status = 200) => {
    const fetch_mock = vi.fn(async (..._args: unknown[]) => new Response(JSON.stringify(body), { status }))
    vi.stubGlobal('fetch', fetch_mock)
    return fetch_mock
}

afterEach(() => vi.unstubAllGlobals())

test('closing a corporation puts recruitment_active: false', async () => {
    const fetch_mock = answer({ recruitment_active: false })
    expect(await set_corporation_takes_applications('token', 98000001, false)).toEqual({ recruitment_active: false })
    const [url, init] = fetch_mock.mock.calls[0] as [string, RequestInit]
    expect(String(url)).toMatch(/\/corporations\/98000001\/takes_applications$/)
    expect(init.method).toBe('PUT')
    expect(JSON.parse(String(init.body))).toEqual({ recruitment_active: false })
})

test('a refused save answers null', async () => {
    answer({ detail: 'not_allowed' }, 403)
    expect(await set_corporation_takes_applications('token', 98000001, false)).toBeNull()
})

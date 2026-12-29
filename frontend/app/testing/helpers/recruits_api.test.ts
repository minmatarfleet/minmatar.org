import { afterEach, expect, it, vi } from 'vitest'

import { get_recruits } from '@helpers/api.minmatar.org/applications'
import { recruits_for_leader } from '../../rust/fixtures/features/recruits'

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

it("get_recruits asks for the corporation picked, the caller's own accepts, or the list the API opens", async () => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    const fetch = vi.fn(async (..._: [string, RequestInit]) => new Response(JSON.stringify(recruits_for_leader)))
    vi.stubGlobal('fetch', fetch)

    expect(await get_recruits('token', 98000001)).toEqual(recruits_for_leader)
    const [url, options] = fetch.mock.calls[0]
    expect(url).toMatch(/\/api\/applications\/recruits\?corporation_id=98000001$/)
    expect(options.headers).toMatchObject({ Authorization: 'Bearer token' })

    await get_recruits('token', 'mine')
    expect(fetch.mock.calls[1][0]).toMatch(/\/api\/applications\/recruits\?mine=true$/)

    await get_recruits('token')
    expect(fetch.mock.calls[2][0]).toMatch(/\/api\/applications\/recruits$/)
})

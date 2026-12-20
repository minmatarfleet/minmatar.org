import { afterEach, describe, expect, it, vi } from 'vitest'

import { get_locations, get_locations_by_ids, get_market_locations } from '@helpers/api.minmatar.org/locations'
import { get_friend_oauth_redirect_url } from '@helpers/env'

const LOCATIONS = [
    { location_id: 1, market_active: true, solar_system_id: 30002537, solar_system_name: 'Amamake' },
    { location_id: 2, market_active: false, solar_system_id: 30002538, solar_system_name: 'Vard' },
]

function mock_fetch(body: unknown = LOCATIONS, status = 200) {
    const fetch_mock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) =>
        new Response(JSON.stringify(body), { status }))
    vi.stubGlobal('fetch', fetch_mock)
    return fetch_mock
}

function authorization(fetch_mock: ReturnType<typeof mock_fetch>, call = 0) {
    return new Headers(fetch_mock.mock.calls[call][1]?.headers as HeadersInit).get('authorization')
}

describe('locations the viewer may see', () => {
    afterEach(() => vi.unstubAllGlobals())

    it('asks the API as the signed-in pilot', async () => {
        const fetch_mock = mock_fetch()
        expect(await get_locations('pilot-token')).toHaveLength(2)
        expect(authorization(fetch_mock)).toBe('Bearer pilot-token')
    })

    it('asks anonymously without a token', async () => {
        const fetch_mock = mock_fetch()
        await get_locations()
        expect(authorization(fetch_mock)).toBeNull()
    })

    it('shares one request between concurrent callers with the same token only', async () => {
        const fetch_mock = mock_fetch()
        await Promise.all([get_locations('a'), get_locations('a'), get_locations('b')])
        expect(fetch_mock).toHaveBeenCalledTimes(2)
    })

    it('filters by id and by market for that viewer', async () => {
        const fetch_mock = mock_fetch()
        expect((await get_locations_by_ids([2], 'pilot-token')).map(l => l.location_id)).toEqual([2])
        expect((await get_market_locations('pilot-token')).map(l => l.location_id)).toEqual([1])
        expect(authorization(fetch_mock, 1)).toBe('Bearer pilot-token')
    })

    it('reports a failed fetch', async () => {
        vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('down') }))
        await expect(get_locations('x')).rejects.toThrow('Error fetching locations')
    })
})

describe('friend sign-in return address', () => {
    it('returns to the friend login page of this site', () => {
        expect(get_friend_oauth_redirect_url()).toMatch(/\/friend\/login$/)
    })
})

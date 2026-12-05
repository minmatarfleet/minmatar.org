// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { get_affiliation_impact, get_affiliation_type, get_affiliation_types, search_affiliation_corporations } from '@helpers/api.minmatar.org/affiliation_types'
import { set_corporation_affiliation } from '@helpers/api.minmatar.org/corporations'

const calls = () => client.api_request.mock.calls.map(([url, options]) => [url.split('/api/eveonline/corporations/')[1], options.method])

beforeEach(() => client.api_request.mockReset())

test("the page's reads ask the affiliation type endpoints as the viewer", async () => {
    await get_affiliation_types('token')
    await get_affiliation_type('token', 3)
    await search_affiliation_corporations('token', 3, 'test corp')
    await get_affiliation_impact('token', 3, 98000001, 'remove')

    expect(calls().map(([url]) => url)).toEqual([
        'affiliation-types',
        'affiliation-types/3',
        'affiliation-types/3/corporation-search?q=test+corp',
        'affiliation-types/3/impact?corporation_id=98000001&action=remove',
    ])
    expect(client.api_request.mock.calls.every(([, options]) => options.token === 'token')).toBe(true)
})

test('listing a corporation puts it and unlisting deletes it', async () => {
    await set_corporation_affiliation('token', 98000001, 3, true)
    await set_corporation_affiliation('token', 98000001, 3, false)

    expect(calls()).toEqual([
        ['corporations/98000001/affiliations/3', 'PUT'],
        ['corporations/98000001/affiliations/3', 'DELETE'],
    ])
})

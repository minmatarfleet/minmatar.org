// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { get_corporation_affiliations, set_corporation_affiliation } from '@helpers/api.minmatar.org/corporations'

beforeEach(() => client.api_request.mockReset())

test("a corporation's affiliations are read with the viewer's token", async () => {
    await get_corporation_affiliations('token', 98000001)

    const [url, options] = client.api_request.mock.calls[0]
    expect(url).toMatch(/\/corporations\/98000001\/affiliations$/)
    expect(options.token).toBe('token')
})

test('listing a corporation puts it and unlisting deletes it', async () => {
    await set_corporation_affiliation('token', 98000001, 3, true)
    await set_corporation_affiliation('token', 98000001, 3, false)

    expect(client.api_request.mock.calls.map(([, options]) => options.method)).toEqual(['PUT', 'DELETE'])
})

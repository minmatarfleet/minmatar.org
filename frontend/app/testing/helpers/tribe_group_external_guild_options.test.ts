// @vitest-environment node
import { expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { get_group_external_guild_options } from '@helpers/api.minmatar.org/tribes'

test("a server Discord can't read gives no options, not the error body", async () => {
    client.api_request.mockResolvedValue({ detail: "Couldn't read the roles of Fishermen." })

    expect(await get_group_external_guild_options('token', 7, '9500001')).toBeNull()
})

test('a readable server gives its roles and channels', async () => {
    client.api_request.mockResolvedValue({ roles: [], channels: [] })

    expect(await get_group_external_guild_options('token', 7, '9500001')).toEqual({ roles: [], channels: [] })
})

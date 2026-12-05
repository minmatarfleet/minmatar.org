// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_response: vi.fn(), api_request: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_response: client.api_response,
    api_request: client.api_request,
}))

import { get_group_external_guild, save_group_external_guild } from '@helpers/api.minmatar.org/tribes'

const answer = (status: number, body: unknown) => new Response(JSON.stringify(body), { status })

beforeEach(() => client.api_response.mockReset())

test('a saved binding comes back as the data', async () => {
    client.api_response.mockResolvedValue(answer(200, { binding: null, guilds: [], can_edit: true }))

    const result = await save_group_external_guild('token', 7, { guild_id: '1', member_role_id: '2', is_active: true })

    expect(result.error).toBeNull()
    expect(result.data?.can_edit).toBe(true)
    expect(client.api_response.mock.calls[0][1].method).toBe('PUT')
})

test("a refused binding comes back as the API's reason", async () => {
    client.api_response.mockResolvedValue(answer(502, { detail: "Couldn't read the roles of Fishermen." }))

    const result = await save_group_external_guild('token', 7, { guild_id: '1', member_role_id: '2', is_active: true })

    expect(result).toEqual({ data: null, error: "Couldn't read the roles of Fishermen." })
})

test("the binding is read with the viewer's token", async () => {
    client.api_request.mockResolvedValue({ binding: null })

    await get_group_external_guild('token', 7)

    expect(client.api_request.mock.calls[0][1].token).toBe('token')
})

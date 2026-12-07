// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_response: vi.fn(), api_request: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_response: client.api_response,
    api_request: client.api_request,
}))

import { get_group_ranks, save_group_rank } from '@helpers/api.minmatar.org/tribes'

const answer = (status: number, body: unknown) => new Response(JSON.stringify(body), { status })

beforeEach(() => {
    client.api_response.mockReset()
})

test('a Discord failure (502) comes back as the reason, not a thrown error', async () => {
    client.api_response.mockResolvedValue(answer(502, { detail: "Discord didn't answer." }))

    const result = await save_group_rank('token', 7, 21, { discord_role: true })

    expect(result).toEqual({ data: null, error: "Discord didn't answer." })
    expect(client.api_response.mock.calls[0][1].allow).toContain(502)
})

test('add, change and remove use their own methods', async () => {
    client.api_response.mockImplementation(async () => answer(200, { ranks: [], can_link_roles: false }))

    await save_group_rank('token', 7, null, { name: 'FC' })
    await save_group_rank('token', 7, 21, { name: 'FC' })
    await save_group_rank('token', 7, 21, null)

    expect(client.api_response.mock.calls.map(([url, options]) => [url.split('/api/tribes')[1], options.method])).toEqual([
        ['/groups/7/ranks', 'POST'],
        ['/groups/7/ranks/21', 'PATCH'],
        ['/groups/7/ranks/21', 'DELETE'],
    ])
})

test("a group's ranks are read with the viewer's token", async () => {
    client.api_request.mockResolvedValue({ ranks: [], can_link_roles: false })

    await get_group_ranks('token', 7)

    expect(client.api_request.mock.calls[0][1].token).toBe('token')
})

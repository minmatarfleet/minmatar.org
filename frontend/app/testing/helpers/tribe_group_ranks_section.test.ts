// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({ get_group_ranks: vi.fn(), save_group_rank: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/tribes', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/tribes')>()),
    ...api,
}))

import { ranks_section } from '@helpers/fetching/tribe_group_ranks_section'

const post = (query: string, fields: Record<string, string> = {}) => {
    const body = new URLSearchParams(fields)
    const request = new Request('http://localhost/partial', { method: 'POST', body })
    return ranks_section('token', 7, request, new URLSearchParams(query), (key) => key)
}

beforeEach(() => {
    api.save_group_rank.mockReset()
    api.save_group_rank.mockResolvedValue({ data: { ranks: [], can_link_roles: true }, error: null })
})

test('saving a row never takes a Discord role off', async () => {
    await post('op=save&rank=21', { name: 'Strategic', sort_order: '10', role_field: '1' })

    expect(api.save_group_rank).toHaveBeenCalledWith('token', 7, 21, { name: 'Strategic', sort_order: 10 })
})

test('ticking the box gives a role under the typed name', async () => {
    await post('op=save&rank=22', { name: 'Skirmish', role_field: '1', discord_role: '1', role_name: 'Skirmish FC' })

    expect(api.save_group_rank).toHaveBeenCalledWith('token', 7, 22, {
        name: 'Skirmish', discord_role: true, role_name: 'Skirmish FC',
    })
})

test('removing a role is its own request', async () => {
    const result = await post('op=unlink&rank=21')

    expect(api.save_group_rank).toHaveBeenCalledWith('token', 7, 21, { discord_role: false })
    expect(result.status?.kind).toBe('success')
})

test('removing a role needs a rank', async () => {
    expect((await post('op=unlink')).bad_request).toBe(true)
    expect(api.save_group_rank).not.toHaveBeenCalled()
})

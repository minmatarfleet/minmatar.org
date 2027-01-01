// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_group_ranks: vi.fn(),
    get_tribe_group: vi.fn(),
    get_tribe_group_roster: vi.fn(),
    set_member_rank: vi.fn(),
}))

vi.mock('@helpers/api.minmatar.org/tribes', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/tribes')>()),
    ...api,
}))

import { member_rank_control } from '@helpers/tribe_member_ranks'
import { members_section } from '@helpers/fetching/tribe_group_members_section'

const RANKS = [
    { id: 1, name: 'Strategic FC', discord_role: 'Strategic FC' },
    { id: 2, name: 'Skirmish FC', discord_role: null },
]

test('a chief can give ranks without a Discord role only', () => {
    const control = member_rank_control(RANKS, null, false, 'No rank')

    expect(control.holds_role_rank).toBe(false)
    expect(control.options.map((o) => [o.value, o.selected, o.disabled])).toEqual([
        ['', true, false],
        ['1', false, true],
        ['2', false, false],
    ])
    expect(control.options[1].label).toBe('Strategic FC (Strategic FC)')
})

test('a chief can take a member off a rank with a Discord role, not give another one', () => {
    const ranks = [...RANKS, { id: 3, name: 'Doctrine FC', discord_role: 'Doctrine FC' }]
    const control = member_rank_control(ranks, 1, false, 'No rank')

    expect(control.holds_role_rank).toBe(true)
    expect(control.options.map((o) => [o.value, o.selected, o.disabled])).toEqual([
        ['', false, false],
        ['1', true, false],
        ['2', false, false],
        ['3', false, true],
    ])
})

test('the People Team can give any rank', () => {
    const control = member_rank_control(RANKS, 1, true, 'No rank')

    expect(control.holds_role_rank).toBe(false)
    expect(control.options.every((o) => !o.disabled)).toBe(true)
})

const post = (query: string, fields: Record<string, string> = {}) => {
    const request = new Request('http://localhost/partial', { method: 'POST', body: new URLSearchParams(fields) })
    return members_section('token', 3, 7, request, new URLSearchParams(query), (key) => key)
}

beforeEach(() => {
    for (const fn of Object.values(api)) fn.mockReset()
    api.get_tribe_group.mockResolvedValue({ member_count: 1 })
    api.get_tribe_group_roster.mockResolvedValue([])
    api.get_group_ranks.mockResolvedValue({ ranks: [], can_link_roles: false })
    api.set_member_rank.mockResolvedValue({ data: { membership_id: 9, rank_id: 2, rank_name: 'Skirmish FC' }, error: null })
})

test('a change sends the chosen rank, and none for the empty option', async () => {
    api.get_tribe_group_roster.mockResolvedValue([{ membership_id: 9, primary_character_name: 'Runa Sted' }])
    expect((await post('membership=9', { rank_id: '2' })).toast).toEqual({ text: 'tribes.toast.ranked' })
    expect(api.set_member_rank).toHaveBeenCalledWith('token', 7, 9, 2)

    await post('membership=9', { rank_id: '' })
    expect(api.set_member_rank).toHaveBeenLastCalledWith('token', 7, 9, null)
})

test('the API reason shows in a red toast', async () => {
    api.set_member_rank.mockResolvedValue({ data: null, error: 'Only the People Team can give a rank with a Discord role.' })

    const result = await post('membership=9', { rank_id: '1' })

    expect(result.toast).toEqual({ text: 'tribes.toast.rank_failed. Only the People Team can give a rank with a Discord role.', tone: 'failed' })
    expect(result.ranks).not.toBeNull()
})

test('a change needs a member and a valid rank', async () => {
    expect((await post('', { rank_id: '2' })).bad_request).toBe(true)
    expect((await post('membership=9', { rank_id: 'x' })).bad_request).toBe(true)
    expect(api.set_member_rank).not.toHaveBeenCalled()
})

test('a viewer the ranks API refuses is forbidden', async () => {
    api.get_group_ranks.mockResolvedValue(null)

    const request = new Request('http://localhost/partial')
    expect((await members_section('token', 3, 7, request, new URLSearchParams(), (key) => key)).forbidden).toBe(true)
})

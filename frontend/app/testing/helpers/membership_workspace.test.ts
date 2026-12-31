import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_tribe_group: vi.fn(),
    get_membership_queue: vi.fn(),
    get_membership_review: vi.fn(),
    get_group_invitations: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/tribes', () => api)

import { load_membership_queue, load_membership_workspace } from '@helpers/fetching/membership_workspace'
import { read_membership_state } from '@helpers/membership_page'

const rows = {
    requests: [{ membership_id: 1, state: 'qualified' }],
    members: [{ membership_id: 10, state: 'active' }],
    inactive: [{ membership_id: 11, state: 'inactive' }],
}
const state = (query: string) => read_membership_state(new URLSearchParams(query))

beforeEach(() => {
    vi.clearAllMocks()
    api.get_tribe_group.mockResolvedValue({ id: 950, name: 'Dreads' })
    api.get_membership_queue.mockImplementation(async (_t, _tr, _g, view: keyof typeof rows) => ({ rows: rows[view] }))
    api.get_membership_review.mockImplementation(async (_t, _tr, _g, id: number) => ({ membership_id: id }))
    api.get_group_invitations.mockResolvedValue([
        { id: 5, status: 'pending', dm_status: 'sent', expires_at: '2026-11-06T00:00:00Z', character_name: 'Doran Kett' },
        { id: 6, status: 'accepted', dm_status: 'sent', expires_at: '2026-11-06T00:00:00Z', character_name: 'Hela Brutori' },
    ])
})

describe('load_membership_queue', () => {
    it('lists former members after members', async () => {
        expect((await load_membership_queue('t', 901, 950, 'members')).map((row) => row.membership_id)).toEqual([10, 11])
        expect((await load_membership_queue('t', 901, 950, 'requests')).map((row) => row.membership_id)).toEqual([1])
    })

    it('reads an empty queue as no rows', async () => {
        api.get_membership_queue.mockResolvedValue(null)
        expect(await load_membership_queue('t', 901, 950, 'members')).toEqual([])
    })
})

describe('load_membership_workspace', () => {
    it("renders the open tab's pilot with the page", async () => {
        const data = await load_membership_workspace('t', 901, 950, state('m=11&filter=inactive'))
        expect(data).toMatchObject({ tab: 'members', selected_member: 11, first_invitation: null, first_review: { membership_id: 11 } })
        expect(data.tribe_group.name).toBe('Dreads')
    })

    it('opens the first invite on the Invited filter, without asking for a review', async () => {
        const data = await load_membership_workspace('t', 901, 950, state('tab=members&filter=invited'))
        expect(data).toMatchObject({ selected_member: -5, first_invitation: { id: 5 }, first_review: null })
        // The pilot who joined is a member, not an invite.
        expect(data.members.map((row) => row.membership_id)).toEqual([10, 11, -5])
        expect(api.get_membership_review).not.toHaveBeenCalled()
    })

    it('reuses what the caller loaded and opens no pilot on Audit', async () => {
        const data = await load_membership_workspace('t', 901, 950, state('tab=audit'), { id: 950 } as any, { requests: [], members: [] })
        expect(api.get_tribe_group).not.toHaveBeenCalled()
        expect(api.get_membership_queue).not.toHaveBeenCalled()
        expect(data.first_review).toBeNull()
    })

    it('keeps the page when invitations or the review fail', async () => {
        api.get_group_invitations.mockRejectedValue(new Error('down'))
        api.get_membership_review.mockRejectedValue(new Error('down'))
        const data = await load_membership_workspace('t', 901, 950, state(''))
        expect(data).toMatchObject({ tab: 'requests', selected_request: 1, first_review: null })
    })
})

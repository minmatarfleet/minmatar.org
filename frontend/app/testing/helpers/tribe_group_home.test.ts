import { describe, expect, it } from 'vitest'
import { find_group_tribe_id, moved_group_path } from '@helpers/tribe_group_home'

const tribes = async () => [{ id: 1 }, { id: 4 }, { id: 5 }]
const groups_by_tribe: Record<number, { id: number }[]> = {
    1: [],
    4: [{ id: 12 }, { id: 13 }],
    5: [{ id: 1 }, { id: 2 }, { id: 18 }],
}
const groups = async (tribe_id: number) => groups_by_tribe[tribe_id] ?? []

describe('find_group_tribe_id', () => {
    it('finds the tribe a moved group lives in now', async () => {
        expect(await find_group_tribe_id(1, tribes, groups)).toBe(5)
        expect(await find_group_tribe_id(13, tribes, groups)).toBe(4)
    })

    it('returns null for a group no tribe holds', async () => {
        expect(await find_group_tribe_id(99, tribes, groups)).toBeNull()
    })

    it('skips a tribe whose groups fail to load', async () => {
        const flaky = async (tribe_id: number) => {
            if (tribe_id === 4) throw new Error('down')
            return groups(tribe_id)
        }
        expect(await find_group_tribe_id(18, tribes, flaky)).toBe(5)
    })

    it('returns null when the tribes list fails', async () => {
        const down = async () => { throw new Error('down') }
        expect(await find_group_tribe_id(1, down, groups)).toBeNull()
    })
})

describe('moved_group_path', () => {
    it('points an old Capitals link at the group in its new tribe', () => {
        expect(moved_group_path(1, 5, 1)).toBe('/alliance/tribes/5/1/')
    })

    it('keeps the 404 when the group was not found or did not move', () => {
        expect(moved_group_path(1, null, 1)).toBeNull()
        expect(moved_group_path(5, 5, 1)).toBeNull()
    })
})

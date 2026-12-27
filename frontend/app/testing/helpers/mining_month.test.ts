import { describe, expect, it } from 'vitest'

import { apply_login_href, days_left, format_m3, goal_percent, list_rows, you_state } from '@helpers/mining_month'

describe('format_m3', () => {
    it('writes millions, thousands and small numbers', () => {
        expect(format_m3(112_700_000)).toBe('112.7M')
        expect(format_m3(220_000_000)).toBe('220M')
        expect(format_m3(999_960)).toBe('1M')
        expect(format_m3(600_000)).toBe('600k')
        expect(format_m3(84_200)).toBe('84k')
        expect(format_m3(950)).toBe('950')
        expect(format_m3(0)).toBe('0')
    })
})

describe('apply_login_href', () => {
    it('offers the log in to a signed-out visitor only where they can apply', () => {
        expect(apply_login_href(false, false, '/login')).toBe('/login')
        expect(apply_login_href(false, true, '/login')).toBeNull()
        expect(apply_login_href(true, false, '/login')).toBeNull()
    })
})

describe('goal_percent', () => {
    it('stays between 0 and 100', () => {
        expect(goal_percent(50, 200)).toBe(25)
        expect(goal_percent(300, 200)).toBe(100)
        expect(goal_percent(300, 0)).toBe(0)
    })
})

describe('days_left', () => {
    it('counts the days after today in the running month only', () => {
        expect(days_left('2026-12', '2026-12-25')).toBe(6)
        expect(days_left('2026-12', '2026-12-31')).toBe(0)
        expect(days_left('2027-02', '2027-02-01')).toBe(27)
        expect(days_left('2026-11', '2026-12-25')).toBeNull()
    })
})

const you = { mined_m3: 1_800_000, previous_m3: 2_400_000, has_mining_access: true }

describe('you_state', () => {
    it('says what is left to beat the month before', () => {
        expect(you_state(you)).toEqual({ kind: 'behind', amount: 600_000, percent: 75 })
    })

    it('says when the month before is passed', () => {
        expect(you_state({ ...you, mined_m3: 3_000_000 })).toEqual({ kind: 'ahead', amount: 600_000, percent: 100 })
    })

    it('has no bar without a month before', () => {
        expect(you_state({ ...you, previous_m3: 0 })).toEqual({ kind: 'no_previous', amount: 0, percent: null })
    })

    it('shows nothing mined without access', () => {
        expect(you_state({ ...you, has_mining_access: false })).toEqual({ kind: 'no_access', amount: 0, percent: null })
    })
})

const row = (user_id: number, value: number) => ({ user_id, name: `P${user_id}`, character_id: user_id, value })

describe('list_rows', () => {
    const rows = [row(1, 9), row(2, 8)]

    it('highlights you when you are in the top', () => {
        expect(list_rows(rows, { user_id: 2, place: 2, value: 8 }).map((r) => [r.place, r.is_you]))
            .toEqual([[1, false], [2, true]])
    })

    it('adds your row below the top with your place', () => {
        expect(list_rows(rows, { user_id: 7, place: 17, value: 1 })[2])
            .toMatchObject({ user_id: 7, place: 17, value: 1, is_you: true })
    })

    it('adds your row without a place when you have nothing', () => {
        expect(list_rows(rows, { user_id: 7, place: null, value: 0 })[2].place).toBeNull()
    })

    it('leaves an empty list empty', () => {
        expect(list_rows([], { user_id: 7, place: null, value: 0 })).toEqual([])
    })

    it('adds no row for a viewer who is not in the group', () => {
        expect(list_rows(rows, null)).toHaveLength(2)
    })
})

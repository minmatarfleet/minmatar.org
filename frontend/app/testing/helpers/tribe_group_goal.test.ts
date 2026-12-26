import { describe, expect, it } from 'vitest'

import {
    parse_settings_section,
    tribe_group_settings_nav,
} from '@helpers/tribe_group_settings'
import { goal_from_millions, goal_in_millions } from '@helpers/mining_goal'

const none = { can_manage: false, can_manage_structure: false, can_configure: false, can_seat_chiefs: false }

const sections = (access: Parameters<typeof tribe_group_settings_nav>[0]) =>
    tribe_group_settings_nav(access).flatMap((group) => group.sections)

describe('Monthly goal section', () => {
    it('is a settings section', () => {
        expect(parse_settings_section('goal')).toBe('goal')
    })

    it('is listed only for managers of a group with a goal', () => {
        expect(sections({ ...none, can_manage: true, has_goal: true })).toContain('goal')
        expect(sections({ ...none, can_manage: true })).not.toContain('goal')
        expect(sections({ ...none, can_manage_structure: true, has_goal: true })).not.toContain('goal')
    })
})

describe('goal typed in millions of m³', () => {
    it('reads whole and decimal millions', () => {
        expect(goal_from_millions('225')).toBe(225_000_000)
        expect(goal_from_millions(' 0.5 ')).toBe(500_000)
    })

    it('refuses anything that is not a positive number', () => {
        for (const value of ['', '0', '-3', 'abc', '1e9999', null])
            expect(goal_from_millions(value)).toBeNull()
    })

    it('shows a stored goal in millions', () => {
        expect(goal_in_millions(225_000_000)).toBe('225')
        expect(goal_in_millions(1_500_000)).toBe('1.5')
        expect(goal_in_millions(null)).toBe('')
    })
})

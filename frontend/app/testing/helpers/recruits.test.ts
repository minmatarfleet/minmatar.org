import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'

import { useTranslations } from '@i18n/utils'
import { recruit_status } from '@helpers/corporations/recruits'
import { recruit } from '../../rust/fixtures/features/recruits'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const t = useTranslations('en')
const NOW = new Date('2026-12-28T12:00:00Z')
const words = (fields: Parameters<typeof recruit>[0]) => recruit_status(recruit(fields), t, 'en', NOW)

describe('what a recruit is doing now', () => {
    it.each([
        [{ status: 'not_in_game' }, 'Accepted, not in game yet'],
        [{ status: 'trial', trial_day: 9 }, 'Day 9 of trial'],
        [{ status: 'on_leave' }, 'On leave'],
        [{ status: 'member', member_since: '2026-12-22T08:00:00Z' }, 'Member since Tue 22 Dec'],
        [{ status: 'moved', moved_to: 'Example Corp Two' }, 'Now in Example Corp Two'],
        [{ status: 'left' }, 'Left'],
    ] as const)('%o reads "%s"', (fields, expected) => {
        expect(words(fields)).toBe(expected)
    })

    it('a trial without a day yet is just on trial', () => {
        expect(words({ status: 'trial', trial_day: null })).toBe('On trial')
    })

    it('a date from another year says which, by EVE time', () => {
        expect(words({ status: 'member', member_since: '2025-12-31T23:30:00Z' })).toBe('Member since 31 Dec 2025')
        expect(words({ status: 'member', member_since: '2026-01-01T00:30:00Z' })).toBe('Member since Thu 1 Jan')
    })
})

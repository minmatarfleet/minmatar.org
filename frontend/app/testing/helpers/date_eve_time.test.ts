import { afterAll, beforeAll, describe, expect, it } from 'vitest'

import { eve_clock, eve_day, eve_day_long, eve_day_short, eve_time_text, format_date_time, month_year } from '@helpers/date'
import { eve_clock as schedule_eve_clock, eve_day as schedule_eve_day } from '@helpers/fetching/fleet_schedule'

// EVE time is UTC: run in a zone where local time is a different day.
const original_tz = process.env.TZ
beforeAll(() => { process.env.TZ = 'Pacific/Kiritimati' })
afterAll(() => { process.env.TZ = original_tz })

describe('EVE-time helpers', () => {
    it('run in a non-UTC zone during this test', () => {
        expect(new Date('2026-10-17T23:30:00Z').getDate()).toBe(18)
    })

    it('writes a day the same way everywhere, with the year only in another one', () => {
        const now = new Date('2026-12-28T12:00:00Z')
        expect(eve_day_short('en', '2026-10-17T23:30:00Z', now)).toBe('Sat 17 Oct')
        expect(eve_day_short('en', '2026-10-12', now)).toBe('Mon 12 Oct')
        expect(eve_day_short('en', '2025-12-24T23:30:00Z', now)).toBe('24 Dec 2025')
        expect(eve_day_short('en', '2027-01-01T00:05:00Z', now)).toBe('1 Jan 2027')
        // Still 2026 in EVE time while this machine's zone is in 2027.
        expect(eve_day_short('en', '2026-12-31T23:30:00Z', new Date('2026-12-31T23:40:00Z'))).toBe('Thu 31 Dec')
        expect(eve_day_long('en', '2026-10-17T23:30:00Z')).toBe('17 October 2026')
    })

    it('writes a time and a date with its time, and nothing without a date', () => {
        const now = new Date('2026-12-28T12:00:00Z')
        expect(eve_time_text('2026-10-17T03:05:00Z')).toBe('03:05 EVE')
        expect(format_date_time('en', '2026-12-24T19:00:00Z', now)).toBe('Thu 24 Dec, 19:00 EVE')
        expect(format_date_time('en', '2025-12-24T19:00:00Z', now)).toBe('24 Dec 2025, 19:00 EVE')
        for (const write of [eve_day_short, eve_day_long, format_date_time]) expect(write('en', 'soon')).toBe('')
        expect(eve_time_text('soon')).toBe('')
    })

    it('eve_clock and eve_day read UTC, not local time', () => {
        expect(eve_clock('2026-10-17T23:30:00Z')).toBe('23:30')
        expect(eve_day('2026-10-17T23:30:00Z')).toBe('2026-10-17')
        expect(eve_clock(new Date(Date.UTC(2026, 0, 1, 0, 5)))).toBe('00:05')
    })

    it('month_year reads the month in UTC, not local time', () => {
        // 23:30 UTC on 31 Mar is already 1 Apr in Kiritimati.
        expect(month_year('2026-03-31T23:30:00Z', 'en')).toBe('Mar 2026')
        expect(month_year('2025-12-31T23:59:00Z', 'en')).toBe('Dec 2025')
        expect(month_year('2026-03-31T23:30:00Z', 'es')).toBe(
            new Date('2026-03-31T23:30:00Z').toLocaleDateString('es', { month: 'short', year: 'numeric', timeZone: 'UTC' }),
        )
    })

    it('month_year: first instant of a month, date-only input, no date, other locales', () => {
        expect(month_year('2026-04-01T00:00:00Z', 'en')).toBe('Apr 2026')
        expect(month_year('2026-03-01', 'en')).toBe('Mar 2026')
        expect(month_year('2026-01-31T23:59:59Z')).toBe('Jan 2026')
        expect(month_year(null)).toBe('')
        expect(month_year(undefined)).toBe('')
        expect(month_year('not a date')).toBe('')
        expect(month_year('2026-03-31T23:30:00Z', 'de')).toBe('März 2026')
        expect(month_year('2026-03-31T23:30:00Z', 'fr')).toBe('mars 2026')
        expect(month_year('2026-03-31T23:30:00Z', 'zh')).toBe('2026年3月')
    })

    it('fleet_schedule keeps exporting the same functions', () => {
        expect(schedule_eve_clock).toBe(eve_clock)
        expect(schedule_eve_day).toBe(eve_day)
    })
})

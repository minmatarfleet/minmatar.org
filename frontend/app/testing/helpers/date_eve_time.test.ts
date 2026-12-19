import { afterAll, beforeAll, describe, expect, it } from 'vitest'

import { eve_clock, eve_day, eve_day_short, month_year } from '@helpers/date'
import { eve_clock as schedule_eve_clock, eve_day as schedule_eve_day } from '@helpers/fetching/fleet_schedule'

// EVE time is UTC: run in a zone where local time is a different day.
const original_tz = process.env.TZ
beforeAll(() => { process.env.TZ = 'Pacific/Kiritimati' })
afterAll(() => { process.env.TZ = original_tz })

const SAMPLES = [
    '2026-10-17T23:30:00Z',
    '2026-01-01T00:05:00Z',
    '2026-02-28T12:00:00Z',
    '2026-10-12',
]

describe('EVE-time helpers', () => {
    it('run in a non-UTC zone during this test', () => {
        expect(new Date('2026-10-17T23:30:00Z').getDate()).toBe(18)
    })

    it('eve_day_short matches the inline month/day format it replaced', () => {
        for (const lang of ['en', 'es', 'de', 'zh']) {
            for (const value of SAMPLES) {
                expect(eve_day_short(lang, value)).toBe(
                    new Date(value).toLocaleDateString(lang, { month: 'short', day: 'numeric', timeZone: 'UTC' }),
                )
                expect(eve_day_short(lang, value, { weekday: true })).toBe(
                    new Date(value).toLocaleDateString(lang, { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' }),
                )
            }
        }
        expect(eve_day_short('en', '2026-10-17T23:30:00Z')).toBe('Oct 17')
        expect(eve_day_short('en', '2026-10-17T23:30:00Z', { weekday: true })).toBe('Sat, Oct 17')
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

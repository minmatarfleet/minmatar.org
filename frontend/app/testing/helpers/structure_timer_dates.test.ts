/**
 * A structure timer typed with the wrong year was "added" but never showed on
 * the active board, and the summary ("1 Jan 00:00") hid the year (#3451 IND-10).
 */
import { describe, expect, it } from 'vitest'

import { eve_date_time, timer_in_past } from '@helpers/campaign_manage'

describe('timer_in_past', () => {
    const now = Date.parse('2026-12-06T12:00:00Z')

    it('refuses a timer more than an hour gone', () => {
        expect(timer_in_past('2020-01-01T00:00:00Z', now)).toBe(true)
        expect(timer_in_past('2026-12-06T10:59:00Z', now)).toBe(true)
    })

    it('allows a timer that just came out or is still to come', () => {
        expect(timer_in_past('2026-12-06T11:30:00Z', now)).toBe(false)
        expect(timer_in_past('2026-12-07T19:25:00Z', now)).toBe(false)
    })

    it('leaves an unreadable timer to the required-fields check', () => {
        expect(timer_in_past('', now)).toBe(false)
    })
})

describe('eve_date_time', () => {
    it('shows the year when asked', () => {
        expect(eve_date_time('en', '2020-01-01T00:00:00Z', true)).toContain('2020')
        expect(eve_date_time('en', '2020-01-01T00:00:00Z')).not.toContain('2020')
    })
})

import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'

import { made_on, shown_url, suggested_name } from '@helpers/quiz_links'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const TODAY = new Date('2026-12-24T23:30:00Z')

describe('quiz links', () => {
    it('suggests the place and the EVE day, and nothing for a pilot or elsewhere', () => {
        expect(suggested_name('evejobs', 'r/evejobs', 'en', TODAY)).toBe('r/evejobs, Thu 24 Dec')
        expect(suggested_name('pilot', 'One pilot', 'en', TODAY)).toBe('')
        expect(suggested_name('other', 'Other', 'en', TODAY)).toBe('')
    })

    it('shows the address without https://', () => {
        expect(shown_url('https://my.minmatar.org/go/k7m2xq/quiz')).toBe('my.minmatar.org/go/k7m2xq/quiz')
    })

    it('names the year only when it is another one', () => {
        expect(made_on('2026-12-23T18:00:00Z', 'en', TODAY)).toBe('Wed 23 Dec')
        expect(made_on('2025-12-23T18:00:00Z', 'en', TODAY)).toBe('23 Dec 2025')
    })
})

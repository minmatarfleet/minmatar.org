import { describe, expect, it } from 'vitest'

import { made_on, shown_url, suggested_name } from '@helpers/quiz_links'

const TODAY = new Date('2026-12-24T23:30:00Z')

describe('quiz links', () => {
    it('suggests the place and the EVE day, and nothing for a pilot or elsewhere', () => {
        expect(suggested_name('evejobs', 'r/evejobs', 'en', TODAY)).toBe('r/evejobs, Dec 24')
        expect(suggested_name('pilot', 'One pilot', 'en', TODAY)).toBe('')
        expect(suggested_name('other', 'Other', 'en', TODAY)).toBe('')
    })

    it('shows the address without https://', () => {
        expect(shown_url('https://my.minmatar.org/go/k7m2xq/quiz')).toBe('my.minmatar.org/go/k7m2xq/quiz')
    })

    it('names the year only when it is another one', () => {
        expect(made_on('2026-12-23T18:00:00Z', 'en', TODAY)).toBe('Dec 23')
        expect(made_on('2025-12-23T18:00:00Z', 'en', TODAY)).toBe('Dec 23, 2025')
    })
})

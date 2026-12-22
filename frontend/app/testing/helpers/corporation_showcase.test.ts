import { describe, expect, it } from 'vitest'

import { corporation_logo_items, showcase_corporations, slide_text } from '@helpers/corporations/showcase'

const corporation = (corporation_id: number, corporation_name: string, prime_timezones?: string[]) =>
    ({ corporation_id, corporation_name, prime_timezones })

describe('corporations showcase', () => {
    it('puts the largest first, whether or not it has art, and trials last whatever their size', () => {
        const names = showcase_corporations([
            { ...corporation(1, 'Large trial'), member_count: 500, trial: true },
            { ...corporation(2, 'Rattini Tribe'), member_count: 30, trial: false },
            { ...corporation(3, 'Small trial'), member_count: 5, trial: true },
            { ...corporation(4, 'Minmatar Extraction Company'), member_count: 188 },
            { ...corporation(5, 'Newest'), member_count: 338, trial: false },
        ]).map((item) => item.corporation_name)
        expect(names).toEqual(['Newest', 'Minmatar Extraction Company', 'Rattini Tribe', 'Large trial', 'Small trial'])
    })

    it('puts an unknown size after the known ones, and equal sizes by id', () => {
        const ids = showcase_corporations([
            { ...corporation(1, 'Unknown'), member_count: null },
            { ...corporation(3, 'Later'), member_count: 20 },
            { ...corporation(2, 'Earlier'), member_count: 20 },
        ]).map((item) => item.corporation_id)
        expect(ids).toEqual([2, 3, 1])
    })

    it('leaves out the corporations that do not recruit', () => {
        expect(showcase_corporations([corporation(98735318, 'Minmatar Fleet Holdings')])).toEqual([])
    })

    it('keeps the timezone order it was given, and none when none is listed', () => {
        const [first, second] = corporation_logo_items(
            [corporation(1, 'Rattini Tribe', ['US', 'EU']), corporation(2, 'New')],
            (path) => `/de${path}`,
        )
        expect(first.timezones).toEqual(['US', 'EU'])
        expect(first.href).toBe('/de/alliance/corporations/rattini-tribe/')
        expect(second.timezones).toEqual([])
    })

    it('falls back to a short biography on the slide, never a long one', () => {
        expect(slide_text({ introduction: ' Hello ', biography: 'Bio' })).toBe('Hello')
        expect(slide_text({ introduction: ' ', biography: 'Bio' })).toBe('Bio')
        expect(slide_text({ introduction: '', biography: 'x'.repeat(401) })).toBe('')
        expect(slide_text({} as any)).toBe('')
    })
})

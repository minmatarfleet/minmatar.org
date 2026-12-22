import { describe, expect, it } from 'vitest'

import { corporation_logo_items, showcase_corporations, slide_text } from '@helpers/corporations/showcase'

const corporation = (corporation_id: number, corporation_name: string, prime_timezones?: string[]) =>
    ({ corporation_id, corporation_name, prime_timezones })

describe('corporations showcase', () => {
    it('puts corporations with art first, the rest by id, and the extraction company last', () => {
        const names = showcase_corporations([
            corporation(5, 'Minmatar Extraction Company'),
            corporation(9, 'Newest'),
            corporation(7, 'New'),
            corporation(3, 'Soltech Armada'),
            corporation(8, 'Rattini Tribe'),
        ]).map((item) => item.corporation_name)
        expect(names).toEqual(['Rattini Tribe', 'Soltech Armada', 'New', 'Newest', 'Minmatar Extraction Company'])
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

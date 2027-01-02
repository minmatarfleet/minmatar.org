import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, it } from 'vitest'

import MinmatarExtractionCompany from '@components/blocks/MinmatarExtractionCompany.astro'
import { SLIDE_TEXT_MAX, corporation_logo_items, logo_row_order, name_line_length, showcase_corporations, slide_text } from '@helpers/corporations/showcase'

const corporation = (corporation_id: number, corporation_name: string) =>
    ({ corporation_id, corporation_name })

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

    it('links each logo to its page', () => {
        const [first] = corporation_logo_items(
            [corporation(1, 'Rattini Tribe')],
            (path) => `/de${path}`,
        )
        expect(first.href).toBe('/de/alliance/corporations/rattini-tribe/')
    })

    it('goes round with the open logo in the middle of the five on show', () => {
        expect(logo_row_order(13, 0).slice(0, 5)).toEqual([11, 12, 0, 1, 2])
        expect(logo_row_order(13, 12).slice(0, 5)).toEqual([10, 11, 12, 0, 1])
        expect([...logo_row_order(13, 6)].sort((a, b) => a - b)).toEqual(Array.from({ length: 13 }, (_, i) => i))
    })

    it('shows every logo when there are five or fewer, and starts at the first when none is open', () => {
        expect(logo_row_order(1, 0)).toEqual([0])
        expect(logo_row_order(2, 0)).toEqual([1, 0])
        expect(logo_row_order(3, 0)).toEqual([2, 0, 1])
        expect(logo_row_order(13, -1).slice(0, 5)).toEqual([0, 1, 2, 3, 4])
        expect(logo_row_order(0, -1)).toEqual([])
    })

    it('falls back to a short biography on the slide, never a long one', () => {
        expect(slide_text({ introduction: ' Hello ', biography: 'Bio' })).toBe('Hello')
        expect(slide_text({ introduction: ' ', biography: 'Bio' })).toBe('Bio')
        expect(slide_text({ introduction: '', biography: 'x'.repeat(401) })).toBe('')
        expect(slide_text({} as any)).toBe('')
    })

    const headline = (introduction: string) => slide_text({ introduction, biography: '' })

    it('keeps a headline that fits as it is, line breaks and all', () => {
        const text = 'Live fast!\r\n\r\nJoin us if you dare'
        expect(headline(text)).toBe(text)
        expect(headline('x'.repeat(SLIDE_TEXT_MAX))).toBe('x'.repeat(SLIDE_TEXT_MAX))
    })

    it('cuts a long one after the last whole sentence that fits, without an ellipsis', () => {
        const first = 'The Dark Tribe is slightly less grim than the name suggests... TDT is a tight core of pilots.'
        expect(headline(`${first} ${'We are skirmish focused, '.repeat(6)}and proud.`)).toBe(first)
        expect(headline(`One.\r\n\r\nTwo. L${'ong '.repeat(50)}`)).toBe('One.\r\n\r\nTwo.')
    })

    it('cuts a short biography too', () => {
        expect(slide_text({ introduction: '', biography: `We teach. W${'ord '.repeat(50)}end.` })).toBe('We teach.')
    })

    it('ends on a whole word and an ellipsis when the first sentence is too long', () => {
        const text = headline(`${'word, '.repeat(50)}end.`)
        expect(text).toMatch(/word…$/)
        expect(text.length).toBeLessThanOrEqual(SLIDE_TEXT_MAX)
        expect(headline('x'.repeat(200))).toBe(`${'x'.repeat(SLIDE_TEXT_MAX - 1)}…`)
    })

    it('cuts the words of a slide whose corporation wrote none', async () => {
        const html = await (await AstroContainer.create()).renderToString(MinmatarExtractionCompany as any, {
            props: { corporation: corporation(98838663, 'Minmatar Extraction Company') },
        })
        expect(html).toContain('liberated yet.')
        expect(html).not.toContain('invented half of it')
    })

    it('counts the longer line of a name on two lines', () => {
        expect(name_line_length('Minmatar Extraction Company')).toBe('Extraction Company'.length)
        expect(name_line_length('Every Little Helps.')).toBe('Every Little'.length)
        expect(name_line_length('Redux.')).toBe('Redux.'.length)
    })
})

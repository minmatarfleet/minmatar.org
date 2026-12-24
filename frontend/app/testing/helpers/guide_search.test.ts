// @vitest-environment node
// The Learning Center's guide search (#3804): a result is the part of the guide that matched.
import { describe, expect, it } from 'vitest'

import { getPublishedGuides, guides } from '@/data/guides'
import { guidePath } from '@/data/guides/urls'
import { GUIDE_SEARCH_MAX, search_guides, search_text } from '@helpers/guides/search'

const titles = (query: string) => search_guides(query).map(({ title }) => title)
const published_paths = new Set(getPublishedGuides().map(({ slug }) => guidePath(slug)))

describe('search_guides', () => {
    it('finds a ship by name, with the parts about it first', () => {
        const [first, second] = search_guides('thrasher')
        expect(first).toMatchObject({ title: 'Thrasher', subtitle: 'Destroyer Guide', path: '/learning/guides/navy-destroyer-metagame/#thrasher-t1' })
        expect(second.title).toBe('Thrasher Fleet Issue')
    })

    it('opens a guide at its top when the guide itself is named', () => {
        expect(search_guides('mumble')[0].path).toMatch(/^\/learning\/guides\/mumble-guide\//)
        expect(search_guides('destroyer guide')[0]).toMatchObject({ title: 'Destroyer Guide', path: '/learning/guides/navy-destroyer-metagame/' })
    })

    it('ignores case, accents, apostrophes and extra spaces', () => {
        expect(titles('  THRASHER   fleet ')).toEqual(titles('thrasher fleet'))
        expect(titles('thrashér')).toEqual(titles('thrasher'))
    })

    it('matches the start of words, not their middle', () => {
        expect(titles('hrasher')).toEqual([])
    })

    it('needs every word', () => {
        expect(search_guides('thrasher zzzzz')).toEqual([])
    })

    it.each(['', ' ', 'a', '-', '%', '((', '\\'])('finds nothing for %j without failing', (query) => {
        expect(search_guides(query)).toEqual([])
    })

    it('never shows more than twelve results, or a guide that isn’t out yet', () => {
        const coming_soon = guides.filter(({ slug }) => !published_paths.has(guidePath(slug)))
        for (const query of ['fleet', 'ship', 'the', 'warzone', ...coming_soon.map(({ title }) => title)]) {
            const results = search_guides(query)
            expect(results.length).toBeLessThanOrEqual(12)
            for (const { path } of results) {
                const guide = guides.find(({ slug }) => path.startsWith(guidePath(slug)))
                expect(guide && !guide.comingSoon, `${query}: ${path}`).toBe(true)
            }
        }
    })

    it('gives each place once', () => {
        for (const query of ['fleet', 'fit', 'thrasher', 'cap']) {
            const paths = search_guides(query).map(({ path }) => path)
            expect(new Set(paths).size, query).toBe(paths.length)
        }
    })
})

describe('search_text', () => {
    it('trims, joins spaces and cuts a very long search', () => {
        expect(search_text('  a   b ')).toBe('a b')
        expect(search_text(null)).toBe('')
        expect(search_text('x'.repeat(500))).toHaveLength(GUIDE_SEARCH_MAX)
    })
})

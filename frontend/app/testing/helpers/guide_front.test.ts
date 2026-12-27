// @vitest-environment node
// What the Learning Center's front page lists, and what a guide leads to (#3804).
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

import { getPublishedGuides, guideCategories, guides } from '@/data/guides'
import { category_tile_image, cover_tile_image, getGuideCoverImage } from '@/data/guides/covers'
import { MOST_READ_SLUGS, START_HERE_CATEGORY, most_read_guides, next_guides, open_categories, start_here_guides } from '@/data/guides/front'
import { guide_category_path } from '@/data/guides/urls'
import { new_pilot_reading } from '@helpers/guides/reading'
import { extractMarkdownSections, hashPageVersion } from '@helpers/pageProgress'
import { getGuideBySlug } from '@/data/guides'

const on_disk = (path: string) => existsSync(`public${path}`)

describe('the front page', () => {
    it('lists the six most read guides, all of them out', () => {
        expect(most_read_guides().map(({ slug }) => slug)).toEqual(MOST_READ_SLUGS)
        expect(MOST_READ_SLUGS).toHaveLength(6)
    })

    it('has a tile for every category with a guide, and an image on disk for each tile', () => {
        const categories = open_categories()
        expect(categories.length).toBeGreaterThan(3)
        for (const category of categories) expect(on_disk(category_tile_image(category)), category).toBe(true)
        expect(new Set(categories.map(guide_category_path)).size).toBe(categories.length)
        expect(new Set(categories.map(category_tile_image)).size, 'a picture of its own').toBe(categories.length)
    })

    it('has a cover and a tile of its own for every guide', () => {
        const digest = (path: string) => createHash('sha256').update(readFileSync(`public${path}`)).digest('hex')
        const pictures = new Set<string>()
        for (const guide of guides) {
            const cover = getGuideCoverImage(guide)
            expect(on_disk(cover), cover).toBe(true)
            expect(on_disk(cover_tile_image(cover)), cover_tile_image(cover)).toBe(true)
            pictures.add(digest(cover))
        }
        expect(pictures.size).toBe(guides.length)
    })

    it('still has a tile for a category no cover was drawn for', () => {
        for (const category of guideCategories) expect(on_disk(category_tile_image(category)), category).toBe(true)
    })

    it('keeps no cover or tile a guide or category doesn’t use', () => {
        const used = [...guides.map(getGuideCoverImage).map(cover_tile_image), ...guideCategories.map(category_tile_image)].map((path) => path.split('/').pop()!)
        expect(readdirSync('public/images/guides/tiles').filter((name) => !used.includes(name))).toEqual([])
        expect(readdirSync('public/images/guides/covers').filter((name) => !used.includes(name))).toEqual([])
    })

    it('gives the whole row to the overview of a category, one at most', () => {
        const overviews = guides.filter(({ full_row }) => full_row)
        expect(overviews.map(({ slug }) => slug)).toEqual(['faction-warfare-basics', 'isk-ladder'])
        expect(new Set(overviews.map(({ category }) => category)).size).toBe(overviews.length)
    })

    it('lists no guide that was never written', () => {
        expect(guides.some(({ slug }) => slug === 'subcapital-basics')).toBe(false)
    })
})

describe('next_guides', () => {
    it('leads every guide to two others that are out', () => {
        const published = new Set(getPublishedGuides().map(({ slug }) => slug))
        for (const guide of guides) {
            const next = next_guides(guide.slug)
            expect(next, guide.slug).toHaveLength(2)
            expect(next.map(({ slug }) => slug)).not.toContain(guide.slug)
            for (const { slug, comingSoon } of next) expect(published.has(slug) || !comingSoon, slug).toBe(true)
        }
    })

    it('goes on in the same category, and stays among roles for a role', () => {
        const [first, second] = start_here_guides()
        expect(next_guides(first.slug)[0].slug).toBe(second.slug)
        const role = guides.find(({ category }) => category === 'Fleet Roles')!
        expect(next_guides(role.slug).every(({ category }) => category === 'Fleet Roles')).toBe(true)
    })

    it('is empty for a guide that doesn’t exist', () => {
        expect(next_guides('nope')).toEqual([])
    })
})

describe('new_pilot_reading', () => {
    const [first, second] = start_here_guides()
    const markdown = (slug: string) => getGuideBySlug(slug)!.module.rawContent()
    const page = (slug: string, read: number, more = {}) => ({
        page_key: `guides/${slug}`,
        version: hashPageVersion(markdown(slug)),
        read_sections: extractMarkdownSections(markdown(slug)).slice(0, read).map(({ id }) => id),
        is_acknowledged: false,
        last_seen_at: '2026-12-23T00:00:00Z',
        ...more,
    })

    it('starts every guide at nothing read, with nothing to go back to', () => {
        const { start_here, keep_reading } = new_pilot_reading([])
        expect(start_here.map(({ guide }) => guide.category)).toEqual(start_here.map(() => START_HERE_CATEGORY))
        expect(start_here.every(({ percent }) => percent === 0)).toBe(true)
        expect(keep_reading).toBeNull()
    })

    it('goes back to the guide opened last, at its first unread part', () => {
        const { keep_reading } = new_pilot_reading([page(second.slug, 1), page(first.slug, 1)])
        const parts = extractMarkdownSections(markdown(second.slug))
        expect(keep_reading).toMatchObject({ next_part: parts[1].title, path: `/learning/guides/${second.slug}/#${parts[1].id}` })
        expect(keep_reading!.percent).toBe(Math.round(100 / parts.length))
    })

    it('skips a finished guide, and one that was rewritten since', () => {
        const done = extractMarkdownSections(markdown(first.slug)).length
        const { start_here, keep_reading } = new_pilot_reading([page(first.slug, done), page(second.slug, 1, { version: 'old' })])
        expect(start_here[0].percent).toBe(100)
        expect(start_here[1].percent).toBe(0)
        expect(keep_reading).toBeNull()
    })
})

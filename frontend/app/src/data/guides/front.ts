/**
 * What the Learning Center's front page shows, and what a guide leads to when
 * it ends.
 */
import { getGuidesByCategory, getPublishedGuides, guideCategories, guides } from '@/data/guides'
import type { GuideMeta } from '@/data/guides/types'

/**
 * The six guides with the most readers. The site doesn't count reads, PostHog
 * does: these are the top six by people who opened /learning/guides/<slug>/ in
 * the 30 days to 2026-12-23. Refresh the list from the same count.
 */
export const MOST_READ_SLUGS = [
    'navy-destroyer-metagame',
    'faction-warfare-cruiser-guide',
    'navy-frigate-guide',
    'faction-warfare-plexing',
    'faction-warfare-basics',
    'isk-ladder',
]

export const START_HERE_CATEGORY = 'Onboarding'

const FLEET_ROLES_CATEGORY = 'Fleet Roles'

export const guide_name = (guide: Pick<GuideMeta, 'title' | 'short_title'>): string => guide.short_title ?? guide.title

export function most_read_guides(): GuideMeta[] {
    const published = getPublishedGuides()
    return MOST_READ_SLUGS.flatMap((slug) => published.find((guide) => guide.slug === slug) ?? [])
}

/** The guides for a pilot on trial, in reading order. */
export function start_here_guides(): GuideMeta[] {
    return getGuidesByCategory()[START_HERE_CATEGORY] ?? []
}

/** Categories with at least one guide to read. */
export function open_categories(): string[] {
    const by_category = getGuidesByCategory()
    return guideCategories.filter((category) => by_category[category].length > 0)
}

/**
 * The guides to read after this one: the rest of its category, then the
 * categories after it, round to the start. A fleet role leads to the other
 * roles, which the catalog doesn't list.
 */
export function next_guides(slug: string, count = 2): GuideMeta[] {
    const current = guides.find((guide) => guide.slug === slug)
    if (!current) return []

    const by_category = getGuidesByCategory()
    const order = current.category === FLEET_ROLES_CATEGORY
        ? guides.filter((guide) => guide.category === FLEET_ROLES_CATEGORY)
        : guideCategories.flatMap((category) => by_category[category])

    // A guide the catalog leaves out (an abyss fit) leads to its category's first guides.
    const listed = order.findIndex((guide) => guide.slug === slug)
    const start = listed >= 0 ? listed + 1 : Math.max(0, order.findIndex((guide) => guide.category === current.category))
    return [...order.slice(start), ...order.slice(0, start)]
        .filter((guide) => guide.slug !== slug)
        .slice(0, count)
}

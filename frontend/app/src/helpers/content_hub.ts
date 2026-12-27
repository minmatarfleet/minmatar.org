/**
 * The tabs of Our content (`/alliance/content/<tab>/`) and where its old
 * addresses lead: a page per post tag (`/alliance/content/Frontlines/`) and a
 * `#` per series on the one long page (`/alliance/content/#WarzoneReports`).
 */
import { CONTENT_TABS, CONTENT_SERIES } from '@helpers/our_content'
import type { ContentTab } from '@helpers/our_content'

export const CONTENT_PATH = '/alliance/content/'

export const content_tab_path = (tab: ContentTab, series: string | null = null): string =>
    `${CONTENT_PATH}${tab === 'latest' ? '' : `${tab}/`}${series ? `?series=${series}` : ''}`

/** The tab named by the address; Latest has no name of its own there. */
export const find_content_tab = (slug: string | undefined | null): ContentTab | null =>
    CONTENT_TABS.find((tab) => tab !== 'latest' && tab === slug) ?? null

/** Where the posts of a tag are, or null for a tag no tab shows. */
export function content_tag_path(tag: string | undefined | null): string | null {
    const series = CONTENT_SERIES.find((series) => series.tag === tag)
    if (series) return content_tab_path(series.tab, series.tab === 'comics' ? null : series.id)
    if (tag === 'Propaganda') return content_tab_path('posters')
    if (tag === 'Videos') return content_tab_path('videos')
    if (tag === 'Dispatches') return content_tab_path('dispatches')
    return null
}

const OLD_PAGES: Record<string, string> = {
    'Campaigns': '/campaigns/',
    'Warzone Reports': '/warzone/',
    'Our guides': '/guides/',
}

/** Where an old `/alliance/content/<slug>/` address leads, or null when it never was one. */
export const content_hub_redirect = (slug: string | undefined | null): string | null =>
    slug ? OLD_PAGES[slug] ?? content_tag_path(slug) : null

/** The old page's `#` addresses, by hash without the `#`. */
export const CONTENT_HASH_PATHS: Record<string, string> = {
    'WarzoneReports': content_tab_path('reports'),
    'Campaigns': content_tab_path('reports'),
    'Guides': '/guides/',
    'Our_propaganda': content_tab_path('posters'),
    'Propaganda_Poster': content_tab_path('posters'),
    ...Object.fromEntries(['Videos', 'Dispatches', ...CONTENT_SERIES.map(({ tag }) => tag)]
        .map((tag) => [tag.replaceAll(' ', '_'), content_tag_path(tag) as string])),
}

/**
 * The pages people can share (#3979): which titles get the share icon
 * (PageShare), and what a visit through a shared link is recorded as.
 *
 * - The site's own pages come from sitemap.json, and are recorded under their
 *   slug as they always were. `"share": false` there takes the icon away. A tab has
 *   it when the other tabs of its page do, except Settings.
 * - Pages about one thing (a fit, a fleet) are recorded under their own address.
 *   The backend names the kinds in `backend/referrals/pages.py`, with the
 *   page's own access checks; the rest are named here.
 */
import sitemap from '@json/sitemap.json'
import { find_content_tab } from '@helpers/content_hub'
import { t_key } from '@helpers/i18n'
import type { PageFinderUI } from '@dtypes/layout_components'

type Translate = (key: any) => string

export interface SharePage {
    /** What a visit is recorded as: a sitemap slug or an address. */
    page:   string
    /** `site` for the site's own pages. The types in Account > Referrals are `referrals.kind.<kind>`. */
    kind:   string
    /** The page's name, where the website knows it. */
    title:  (t: Translate) => string | undefined
}

/** Pages of the site that aren't in sitemap.json, with the i18n key of their name. */
const UNLISTED_PAGES: Record<string, string> = {
    '/brs/':                        'brs',
    '/voice/':                      'voice.page_title',
    '/posts/':                      'posts.page_title',
    '/posts/trash/':                'posts_trash.page_title',
    '/learning/guides/':            'guides.page_title',
    '/learning/mentors/':           'mentors.page_title',
    '/learning/skillplans/':        'learning.skillplans_page_title',
    '/learning/fleet-roles/':       'learning.tabs.roles',
    '/industry/loyalty/':           'industry.loyalty.page_title',
    '/industry/loyalty/buy/':       'industry.loyalty.page_title',
    '/industry/loyalty/offers/':    'industry.loyalty.offers.page_title',
}

type Match = RegExpMatchArray

interface ItemPage {
    kind:       string
    pattern:    RegExp
    /** The recorded address, when it isn't the one opened: names in an address change, ids don't. */
    page?:      (match: Match) => string
    title?:     (match: Match, t: Translate) => string | undefined
}

const ID = '(\\d+)(?:-[^/]*)?'
const path = (pattern: string) => new RegExp(`^${pattern}/$`)

const ITEM_PAGES: ItemPage[] = [
    { kind: 'fit', pattern: path(`/ships/fittings/(?:normal|render)/${ID}`), page: ([, id]) => `/ships/fittings/normal/${id}/` },
    { kind: 'doctrine', pattern: path(`/ships/doctrines/${ID}`), page: ([, id]) => `/ships/doctrines/${id}/` },
    { kind: 'post', pattern: path('/alliance/propaganda/(?:[^/]*-)?(\\d+)'), page: ([, id]) => `/alliance/propaganda/${id}/` },
    { kind: 'corporation', pattern: path('/alliance/corporations/(?!list/|quiz/)[a-z0-9-]+') },
    { kind: 'tribe', pattern: path('/alliance/tribes/\\d+') },
    { kind: 'tribe_group', pattern: path('/alliance/tribes/\\d+/\\d+') },
    { kind: 'pilot', pattern: path('/alliance/pilots/\\d+') },
    { kind: 'campaign', pattern: path('/campaigns/(?!new/|event-codes/)[\\w-]+') },
    { kind: 'battle_report', pattern: path('/brs/(?!new/)[\\w-]+') },
    { kind: 'battle_report', pattern: path('/campaigns/[\\w-]+/battles/\\d+/report') },
    { kind: 'dscan', pattern: path('/dscan/[\\w-]+') },
    { kind: 'fleet', pattern: path('/fleets/(?:upcoming|history)/\\d+') },
    { kind: 'kill_feed', pattern: path('/fleets/\\d+/kills') },
    { kind: 'certificate', pattern: path('/learning/certificates/[\\w-]+') },
    { kind: 'class', pattern: path('/learning/mentors/classes/(?!new/)[\\w-]+') },
    { kind: 'product', pattern: path('/industry/products/\\d+') },
    { kind: 'structure', pattern: path('/structures/\\d+') },
    { kind: 'standing', pattern: path('/universe/affiliations/(?:alliance|corporation)/\\d+') },
    { kind: 'capitals', pattern: path('/intel/capitals/\\d+') },
    { kind: 'combat_log', pattern: path('/intel/combatlog/\\d+') },
    { kind: 'story', pattern: path('/alliance/story/[\\w-]+') },
    {
        kind: 'moons',
        pattern: path('/intel/moons/([^/]+)'),
        title: ([, system]) => decode(system),
    },
    {
        kind: 'order',
        // Its tabs too, recorded as the order; Settings is the managers' own.
        pattern: path('/(industry/orders|market/fitting_orders)/(\\d+)(?:/(?:fittings|coordinators|loyalty-points))?'),
        page: ([, section, id]) => `/${section}/${id}/`,
        title: ([, , id], t) => t('fitting_buy.order_id').replace('{id}', id),
    },
    {
        kind: 'news',
        pattern: path('/alliance/content/([^/]+)'),
        title: ([, slug], t) => {
            const tab = find_content_tab(slug)
            return tab ? t(`our_content.tab.${tab}`) : decode(slug)
        },
    },
    { kind: 'guide', pattern: path('/learning/guides/[\\w-]+') },
]

function decode(segment: string): string {
    try {
        return decodeURIComponent(segment)
    } catch {
        return segment
    }
}

/** With one slash at the end, as pages are recorded. */
export const normalize_share_path = (pathname: string): string => `${pathname.replace(/\/+$/, '')}/`

// Two entries can share an address: the first published one names it.
const site_pages = new Map((sitemap as PageFinderUI[])
    .filter((page) => !page.path.includes('?'))
    .sort((a, b) => Number(b.publish) - Number(a.publish))
    .reverse()
    .map((page) => [normalize_share_path(page.path), page]))

/** The site's page of that slug, as a visit to it is recorded. */
export function site_page(slug: string): PageFinderUI | undefined {
    return (sitemap as PageFinderUI[]).find((page) => page.slug === slug)
}

export const site_page_title = (slug: string, t: Translate): string | undefined => t(t_key('', slug, '.page_title'))

/** The page at `pathname` if people can share it, else null. */
export function share_page(pathname: string): SharePage | null {
    const address = normalize_share_path(pathname)
    const listed = site_pages.get(address)
    // Home has no title to put an icon beside.
    if (listed) {
        if (listed.share === false || address === '/') return null
        return { page: listed.slug, kind: 'site', title: (t) => site_page_title(listed.slug, t) }
    }

    const unlisted = Object.hasOwn(UNLISTED_PAGES, address) ? UNLISTED_PAGES[address] : null
    if (unlisted) return { page: address, kind: 'site', title: (t) => t(unlisted) }

    for (const { kind, pattern, page, title } of ITEM_PAGES) {
        const match = address.match(pattern)
        if (match) return { page: page?.(match) ?? address, kind, title: (t) => title?.(match, t) }
    }
    return null
}

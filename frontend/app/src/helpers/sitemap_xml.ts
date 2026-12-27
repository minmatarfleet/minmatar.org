import type { PageFinderUI, Permissions } from '@dtypes/layout_components'

import sitemap from '@json/sitemap.json'
import { guides } from '@/data/guides'
import { getGuideCanonicalPath } from '@/data/guides/seo'
import { campaigns } from '@/data/campaigns'
import { ratChronicleChapters } from '@/data/rat-chronicle'
import { ISSUES as newsletter_issues } from '@/data/newsletter'
import { get_disclosed_campaigns } from '@helpers/api.minmatar.org/campaigns'
import { get_doctrines } from '@helpers/api.minmatar.org/doctrines'
import { corporation_path } from '@helpers/corporations/detail'
import { showcase_corporations } from '@helpers/corporations/showcase'
import { get_prod_url } from '@helpers/env'
import { get_corporations_list } from '@helpers/fetching/corporations'
import { doctrine_path } from '@helpers/ship_paths'

export function escapeXml(value: string): string {
    return value
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&apos;')
}

export function getSitemapOrigin(request: Request): string {
    if (import.meta.env.PROD) {
        return get_prod_url().replace(/\/$/, '')
    }
    return new URL(request.url).origin
}

function hasRestrictedPermissions(permissions: Permissions): boolean {
    if (permissions.auth) return true
    if (permissions.group_officer) return true
    if (permissions.team_director) return true
    if (permissions.superuser) return true
    if (permissions.gate) return true
    return false
}

export function isPublicCrawlablePage(page: PageFinderUI): boolean {
    if (!page.publish) return false
    if (page.sitemap === false) return false
    if (!page.permissions) return true
    return !hasRestrictedPermissions(page.permissions)
}

// Public pages that aren't in the page finder.
const MORE_PAGES = [
    '/alliance/corporations/quiz/',
    '/industry/loyalty/',
    '/learning/guides/',
    '/learning/mentors/',
    '/voice/',
] as const

export interface SitemapUrlEntry {
    loc: string
    lastmod?: string
}

export function getPublicSitemapPagePaths(): string[] {
    const paths = new Set<string>(MORE_PAGES)

    for (const page of sitemap as PageFinderUI[]) {
        if (!isPublicCrawlablePage(page)) continue
        paths.add(page.path)
    }

    // A coming-soon guide has a catalog card but no page yet (404).
    for (const guide of guides) {
        if (guide.comingSoon || guide.unlisted) continue
        paths.add(getGuideCanonicalPath(guide))
    }

    // The page finder's short campaign links and /alliance/story/ redirect here.
    for (const campaign of campaigns) {
        if (campaign.hidden) continue
        paths.add(campaign.path)
    }

    for (const chapter of ratChronicleChapters) {
        paths.add(`/alliance/story/${chapter.id}/`)
    }

    for (const issue of newsletter_issues) {
        paths.add(issue.permalink_path)
    }

    return [...paths].sort()
}

/**
 * The corporations on Our corporations, every doctrine and every campaign that
 * isn't a secret. One that can't be read is left out until the next visit.
 */
export async function get_item_paths(): Promise<string[]> {
    const lists = await Promise.allSettled([
        get_corporations_list('alliance').then((corporations) => showcase_corporations(corporations)
            .map(({ corporation_id, corporation_name }) => corporation_path(corporation_id, corporation_name))),
        get_doctrines().then((doctrines) => doctrines
            .filter((doctrine) => !doctrine.retired)
            .map(({ id, name }) => doctrine_path(id, name))),
        get_disclosed_campaigns().then((disclosed) => disclosed.map(({ slug }) => `/campaigns/${slug}/`)),
    ])
    return lists.flatMap((list) => {
        if (list.status === 'fulfilled') return list.value
        console.error('Sitemap:', list.reason)
        return []
    })
}

export function buildUrlsetXml(entries: SitemapUrlEntry[]): string {
    const urlBlocks = entries
        .map(({ loc, lastmod }) => {
            const lastmodXml = lastmod ? `\n    <lastmod>${escapeXml(lastmod)}</lastmod>` : ''
            return `  <url>\n    <loc>${escapeXml(loc)}</loc>${lastmodXml}\n  </url>`
        })
        .join('\n')

    return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urlBlocks}
</urlset>`
}

export function buildSitemapIndexXml(sitemaps: SitemapUrlEntry[]): string {
    const sitemapBlocks = sitemaps
        .map(({ loc, lastmod }) => {
            const lastmodXml = lastmod ? `\n    <lastmod>${escapeXml(lastmod)}</lastmod>` : ''
            return `  <sitemap>\n    <loc>${escapeXml(loc)}</loc>${lastmodXml}\n  </sitemap>`
        })
        .join('\n')

    return `<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${sitemapBlocks}
</sitemapindex>`
}

export const XML_RESPONSE_HEADERS = {
    'Content-Type': 'application/xml; charset=utf-8',
} as const

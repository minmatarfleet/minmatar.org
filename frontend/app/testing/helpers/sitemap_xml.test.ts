import { describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ corporations: vi.fn(), doctrines: vi.fn(), campaigns: vi.fn() }))
vi.mock('@helpers/fetching/corporations', async (original) => ({ ...(await original<object>()), get_corporations_list: api.corporations }))
vi.mock('@helpers/api.minmatar.org/doctrines', async (original) => ({ ...(await original<object>()), get_doctrines: api.doctrines }))
vi.mock('@helpers/api.minmatar.org/campaigns', async (original) => ({ ...(await original<object>()), get_disclosed_campaigns: api.campaigns }))

import {
    buildSitemapIndexXml,
    buildUrlsetXml,
    escapeXml,
    get_item_paths,
    getPublicSitemapPagePaths,
    isPublicCrawlablePage,
} from '@helpers/sitemap_xml'

describe('sitemap_xml', () => {
    it('escapes XML special characters', () => {
        expect(escapeXml(`Tom & Jerry's "ship"`)).toBe(
            'Tom &amp; Jerry&apos;s &quot;ship&quot;',
        )
    })

    it('excludes auth-gated pages from crawlable set', () => {
        expect(
            isPublicCrawlablePage({
                slug: 'account',
                path: '/account/',
                publish: true,
                permissions: { auth: true },
            }),
        ).toBe(false)

        expect(
            isPublicCrawlablePage({
                slug: 'fleets.upcoming',
                path: '/fleets/upcoming/',
                publish: true,
                permissions: { gate: 'fleets.view' },
            }),
        ).toBe(false)

        expect(
            isPublicCrawlablePage({
                slug: 'guides',
                path: '/guides/',
                publish: true,
            }),
        ).toBe(true)
    })

    it('includes guides and public pages in sitemap paths', () => {
        const paths = getPublicSitemapPagePaths()

        expect(paths).toContain('/guides/')
        expect(paths).toContain('/learning/')
        expect(paths).toContain('/legal/privacy/')
        expect(paths).toContain('/legal/terms/')
        // /learning-center/ redirects to /learning/ (#3804).
        expect(paths).not.toContain('/learning-center/')
        expect(paths).toContain('/learning/guides/faction-warfare-basics/')
        expect(paths).toContain('/learning/guides/faction-warfare-advantage/')
        expect(paths).toContain('/learning/guides/navy-destroyer-metagame/')
        expect(paths).toContain('/learning/guides/navy-frigate-guide/')
        expect(paths).toContain('/warzone/')
        expect(paths).toContain('/warzone/yc128-07/')
        expect(paths).not.toContain('/guides/faction-warfare-basics/')
        expect(paths).not.toContain('/account/')
    })

    it('lists pages, not the paths that redirect to them', () => {
        const paths = getPublicSitemapPagePaths()

        // Coming-soon guides have a catalog card but no page (404).
        expect(paths).not.toContain('/learning/guides/subcapital-basics/')

        // /campaigns/<slug>/ and /alliance/story/ redirect; the pages live here.
        expect(paths).not.toContain('/campaigns/hek/')
        expect(paths).not.toContain('/campaigns/auga-yc128/')
        expect(paths).toContain('/alliance/campaigns/hek/')
        expect(paths).toContain('/alliance/campaigns/auga-yc128/')
        expect(paths).not.toContain('/alliance/story/')
        expect(paths).toContain('/alliance/story/rat-genesis/')
        expect(paths).toContain('/alliance/story/dronelands/')
        // Chapter addresses from before the eras redirect too.
        expect(paths).not.toContain('/alliance/story/chapter-1/')

        // Filtered views canonicalise to their page, and the newsletter hub to its latest issue.
        expect(paths.filter((path) => path.includes('?'))).toEqual([])
        expect(paths).not.toContain('/newsletter/')
        expect(paths).toContain('/newsletter/yc128-10/')

        // The old buyback addresses redirect to its tabs.
        expect(paths).not.toContain('/market/buyback/orders/')
        expect(paths).not.toContain('/market/buyback/contracts/')
        expect(paths).toContain('/market/buyback/buy/')
        expect(paths).toContain('/market/buyback/history/')
    })

    it('keeps pages flagged sitemap: false out', () => {
        expect(
            isPublicCrawlablePage({
                slug: 'alliance.story',
                path: '/alliance/story/',
                publish: true,
                sitemap: false,
            }),
        ).toBe(false)
    })

    it('builds valid urlset and sitemap index XML', () => {
        const urlset = buildUrlsetXml([
            { loc: 'https://my.minmatar.org/guides/', lastmod: '2026-06-25' },
        ])
        expect(urlset).toContain('<urlset')
        expect(urlset).toContain('<loc>https://my.minmatar.org/guides/</loc>')

        const index = buildSitemapIndexXml([
            { loc: 'https://my.minmatar.org/sitemap-pages.xml' },
        ])
        expect(index).toContain('<sitemapindex')
        expect(index).toContain('<loc>https://my.minmatar.org/sitemap-pages.xml</loc>')
    })
})

describe('pages that list themselves (#4025)', () => {
    it('has the pages Google was missing, and not the hidden or moved ones', () => {
        const paths = getPublicSitemapPagePaths()
        for (const path of ['/alliance/corporations/quiz/', '/industry/loyalty/', '/voice/', '/learning/guides/', '/learning/mentors/', '/newsletter/yc128-12/'])
            expect(paths).toContain(path)
        for (const path of ['/structures/', '/alliance/corporations/associates/bring/', '/market/fitting_orders/sourcing/'])
            expect(paths).not.toContain(path)
    })

    it('adds every corporation, doctrine and campaign', async () => {
        api.corporations.mockResolvedValue([
            { corporation_id: 1, corporation_name: 'Rattini Tribe' },
            { corporation_id: 98735318, corporation_name: 'Minmatar Fleet Holdings' },
        ])
        api.doctrines.mockResolvedValue([{ id: 59, name: 'Plexing' }])
        api.campaigns.mockResolvedValue([{ slug: 'second-providence-war' }])
        expect(await get_item_paths()).toEqual(['/alliance/corporations/rattini-tribe/', '/ships/doctrines/59-plexing/', '/campaigns/second-providence-war/'])
    })

    it('keeps the rest when one list fails', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {})
        api.corporations.mockRejectedValue(new Error('down'))
        api.doctrines.mockResolvedValue([{ id: 59, name: 'Plexing' }])
        api.campaigns.mockRejectedValue(new Error('down'))
        expect(await get_item_paths()).toEqual(['/ships/doctrines/59-plexing/'])
    })
})

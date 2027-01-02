import { describe, expect, test } from 'vitest'

import { share_page, normalize_share_path } from '@helpers/share_pages'
import { ui } from '@i18n/ui'

const t = (key: string) => (ui.en as Record<string, string>)[key] ?? key

// Which pages have the share icon, and what a visit through one is recorded as (#3979).

describe('the pages of the site', () => {
    test('keep the slug they were always recorded under', () => {
        expect(share_page('/ships/fittings/')).toMatchObject({ page: 'fitting.list', kind: 'site' })
        expect(share_page('/ships/fittings')?.page).toBe('fitting.list')
    })

    test('without a sitemap entry are recorded by address, with their name', () => {
        const page = share_page('/brs/')
        expect(page).toMatchObject({ page: '/brs/', kind: 'site' })
        expect(page?.title(t)).toBe('Battle reports')
    })

    test.each([
        ['/ships/srp/losses/', 'ships.srp.losses', 'Your losses'],
        ['/market/ship-orders/yours/', 'ship_orders_yours', 'Your ship orders'],
        ['/posts/trash/', '/posts/trash/', 'Posts trash'],
    ])('%s has the icon its section has', (path, page, name) => {
        expect(share_page(path)).toMatchObject({ page, kind: 'site' })
        expect(share_page(path)?.title(t)).toBe(name)
    })

    test("an order's tabs are recorded as the order, its Settings not at all", () => {
        for (const tab of ['', 'fittings/', 'coordinators/', 'loyalty-points/'])
            expect(share_page(`/industry/orders/7/${tab}`)).toMatchObject({ page: '/industry/orders/7/', kind: 'order' })
        expect(share_page('/industry/orders/7/coordinators/')?.title(t)).toBe(share_page('/industry/orders/7/')?.title(t))
        expect(share_page('/industry/orders/7/coordinators/')?.title(t)).toContain('7')
        expect(share_page('/industry/orders/7/settings/')).toBeNull()
    })

    test.each(['/', '/account/', '/account/settings/', '/fleets/add/', '/brs/new/', '/structures/manage/', '/posts/399/', '/alliance/propaganda/my_posts/', '/no/such/page/'])(
        '%s has no icon', (path) => expect(share_page(path)).toBeNull(),
    )
})

describe('pages about one thing', () => {
    test.each([
        ['/ships/fittings/normal/12-ac-rifter/', 'fit', '/ships/fittings/normal/12/'],
        ['/ships/fittings/render/12-ac-rifter/', 'fit', '/ships/fittings/normal/12/'],
        ['/alliance/propaganda/the-fall-of-amamake-399/', 'post', '/alliance/propaganda/399/'],
        ['/ships/doctrines/3-armada', 'doctrine', '/ships/doctrines/3/'],
        ['/learning/guides/new-player-fleet/', 'guide', '/learning/guides/new-player-fleet/'],
        ['/brs/abc123', 'battle_report', '/brs/abc123/'],
        ['/dscan/xYz_1/', 'dscan', '/dscan/xYz_1/'],
        ['/fleets/upcoming/124/', 'fleet', '/fleets/upcoming/124/'],
        ['/fleets/history/124/', 'fleet', '/fleets/history/124/'],
        ['/fleets/124/kills/', 'kill_feed', '/fleets/124/kills/'],
        ['/alliance/tribes/4/9/', 'tribe_group', '/alliance/tribes/4/9/'],
        ['/universe/affiliations/alliance/99/', 'standing', '/universe/affiliations/alliance/99/'],
    ])('%s is a %s, recorded as %s', (path, kind, page) => {
        expect(share_page(path)).toMatchObject({ kind, page })
        expect(t(`referrals.kind.${kind}`), 'its type in Account > Referrals').not.toMatch(/^referrals/)
    })

    test('a fit keeps its views when it is renamed', () => {
        expect(share_page('/ships/fittings/normal/12-old-name/')?.page).toBe(share_page('/ships/fittings/normal/12-new-name/')?.page)
    })

    test('a broken escape in an address is not an error', () => {
        expect(share_page('/alliance/content/%E0%A4%A/')?.title(t)).toBe('%E0%A4%A')
    })
})

test('an address ends in one slash', () => {
    expect([normalize_share_path('/brs'), normalize_share_path('/brs//'), normalize_share_path('/')]).toEqual(['/brs/', '/brs/', '/'])
})

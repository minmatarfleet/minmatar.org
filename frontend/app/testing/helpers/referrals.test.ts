import { beforeEach, describe, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({ record_referral: vi.fn(async () => true), get_link_stats: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/referrals', () => api)

import { check_referral_url, get_referral_stats } from '@helpers/fetching/referrals'
import { guides } from '@/data/guides'

const visit = (path: string, ref: string | null = '7', visitor = 0, ip = '203.0.113.7') =>
    check_referral_url(visitor, path, new URLSearchParams(ref === null ? {} : { ref }), ip, 'en')

beforeEach(() => {
    vi.clearAllMocks()
})

describe('a visit through a shared link', () => {
    test.each([
        ['/brs/abc123/', '/brs/abc123/'],
        ['/ships/fittings/normal/12-ac-rifter/', '/ships/fittings/normal/12/'],
        ['/ships/fittings/', 'fitting.list'],
        // A page without the icon still counts as its section, as it did before.
        ['/market/freight/calculator/no-such-page/', 'freight.calculator'],
    ])('%s counts as %s', async (path, page) => {
        await visit(path)
        expect(api.record_referral).toHaveBeenCalledWith(page, 7, '203.0.113.7')
    })

    test('does not count without a code, from oneself, or without an address', async () => {
        await visit('/brs/', null)
        await visit('/brs/', 'nobody')
        await visit('/brs/', '-4')
        await visit('/brs/', '7', 7)
        await visit('/brs/', '7', 0, '')
        expect(api.record_referral).not.toHaveBeenCalled()
    })
})

describe('the list of shared pages', () => {
    const rows = async (...stats: object[]) => {
        api.get_link_stats.mockResolvedValue(stats)
        return get_referral_stats('token', 'en')
    }

    test('names a page about one thing with its type and a link', async () => {
        expect(await rows({ name: '/ships/fittings/normal/12/', kind: 'fit', title: 'AC Rifter', referrals: 46 })).toEqual([
            { title: 'AC Rifter', type: 'Fit', count: 46, target: '/ships/fittings/normal/12/' },
        ])
    })

    test('says only the type of a page the pilot can no longer open', async () => {
        expect(await rows({ name: '', kind: 'fleet', title: null, referrals: 4 })).toEqual([
            { title: 'Fleet', type: undefined, count: 4, target: undefined },
        ])
    })

    test('counts the least viewed pages together', async () => {
        expect(await rows({ name: '', kind: 'more', title: null, referrals: 12 })).toMatchObject([{ title: 'Other pages', count: 12 }])
    })

    test('names the pages of the site, the guides and the pages it only knows by address', async () => {
        const guide = guides.find((entry) => !entry.comingSoon)!
        const result = await rows(
            { name: 'fitting.list', kind: null, title: null, referrals: 9 },
            { name: '/brs/', kind: null, title: null, referrals: 8 },
            { name: `/learning/guides/${guide.slug}/`, kind: null, title: null, referrals: 7 },
            { name: '/alliance/story/our-story/', kind: null, title: null, referrals: 6 },
        )
        expect(result.map(({ title, type }) => [title, type])).toEqual([
            ['Fittings', 'Page'],
            ['Battle reports', 'Page'],
            [guide.title, 'Guide'],
            ['Story', undefined],
        ])
        expect(result[0].target).toBe('/ships/fittings/')
    })

    test('keeps the views of guides on other sites and of pages that are gone', async () => {
        expect(await rows(
            { name: 'wiki_fw_plexing', kind: null, title: null, referrals: 3 },
            { name: 'gone.page', kind: null, title: null, referrals: 1 },
        )).toMatchObject([
            { type: 'Guide', count: 3 },
            { title: 'gone.page', type: 'Deprecated', count: 1 },
        ])
    })
})

// @vitest-environment node
/** The LP store page's two views (#3749): what their partials ask the API for and show. */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

vi.mock('@helpers/api.minmatar.org/loyalty', () => ({
    get_loyalty_offers: vi.fn(),
    get_loyalty_currencies: vi.fn(),
}))

import type { LoyaltyCurrency, LoyaltyOffer } from '@dtypes/api.minmatar.org'
import { get_loyalty_currencies, get_loyalty_offers } from '@helpers/api.minmatar.org/loyalty'
import ConvertPartial from '../../src/pages/partials/loyalty_convert_component.astro'
import OffersPartial from '../../src/pages/partials/loyalty_offers_component.astro'
import { loyalty_offer } from '../helpers/fixtures/loyalty_offers'

const offers_api = vi.mocked(get_loyalty_offers)
const currencies_api = vi.mocked(get_loyalty_currencies)

const booster = loyalty_offer({
    offer_id: 7,
    type_name: 'Navy Cap Booster 400',
    isk_cost: 1_000_000,
    quantity: 20,
    required_items: [{ type_id: 2, name: 'Cap Booster 400', quantity: 20 }],
    other_cost: 130_000,
    input_cost_isk: 1_130_000,
    jita_buy: 100_800,
    conversion_isk_per_lp_buy: 761,
    volume_7d: 248_502,
    volume_30d: 1_418_276,
})

function serve(items: LoyaltyOffer[]) {
    offers_api.mockResolvedValue({ items, total: items.length, limit: 0, offset: 0, rebuilt_at: new Date().toISOString() })
}

async function render(partial: typeof ConvertPartial, params: Record<string, string>) {
    const container = await AstroContainer.create()
    const html = await container.renderToString(partial, {
        request: new Request(`http://localhost/partials/x?${new URLSearchParams(params)}`),
    })
    return { html, text: html.replace(/<style[\s\S]*?<\/style>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ') }
}

beforeEach(() => {
    vi.clearAllMocks()
    serve([booster])
    currencies_api.mockResolvedValue([
        { corporation_id: 1000182, allow_sell: true, default_isk_per_lp: 700 },
        { corporation_id: 1000179, allow_sell: false, default_isk_per_lp: 1000 },
    ] as LoyaltyCurrency[])
})

describe('Basic view', () => {
    test('shows the steps for our militia', async () => {
        const { html, text } = await render(ConvertPartial, { lp: '100,000' })
        expect(text).toContain('Make 76M ISK')
        expect(text).toContain('You need 113M ISK to start.')
        expect(text).toContain('1. Buy in Jita 2,000 Cap Booster 400 13M ISK')
        expect(text).toContain('2. Trade in Hek 100,000 LP 100M ISK')
        expect(text).toContain('3. Sell in Jita 2,000 Navy Cap Booster 400 You get 189M ISK')
        expect(html).toMatch(/<textarea[^>]*>Cap Booster 400 2000<\/textarea>/)
        expect(text).toContain('Sell 100,000 LP to us for 70M')
        expect(offers_api).toHaveBeenCalledWith(expect.objectContaining({
            currency: 1000182, exclude_tags: '1', exclude_blueprints: '1', side: 'buy',
        }))
    })

    test('trades at the other militia\'s station, without our buyback', async () => {
        const { text } = await render(ConvertPartial, { lp: '100000', currency: '1000179' })
        expect(offers_api).toHaveBeenCalledWith(expect.objectContaining({ currency: 1000179 }))
        expect(text).toContain('Trade in Mehatoor')
        expect(text).not.toContain('Not enough ISK?')
    })

    test('drops the shopping step when there is nothing to buy', async () => {
        serve([{ ...booster, required_items: [], other_cost: 0, input_cost_isk: 1_000_000 }])
        const { text } = await render(ConvertPartial, { lp: '100000' })
        expect(text).toContain('1. Trade in Hek')
        expect(text).toContain('2. Sell in Jita')
        expect(text).not.toContain('Copy shopping list')
    })

    test.each([
        ['', [booster], 'Enter your LP'],
        ['999', [booster], 'You need at least 1,000 LP to make a trade.'],
        ['100000', [{ ...booster, volume_7d: 10 }], 'Nothing in this store sells well enough'],
        ['100000', [], 'No Jita prices for this store yet'],
    ])('says why there is no plan (%s LP)', async (lp, items, message) => {
        serve(items)
        expect((await render(ConvertPartial, { lp })).text).toContain(message)
    })

    test('retries with the same LP when the API fails', async () => {
        offers_api.mockRejectedValue(new Error('down'))
        const { html } = await render(ConvertPartial, { lp: '5,000,000', currency: '1000180' })
        expect(html).toContain('currency=1000180')
        expect(html).toContain('lp=5000000')
    })
})

describe('Advanced view', () => {
    test('opens to what the LP makes', async () => {
        const { text } = await render(OffersPartial, { lp: '100,000' })
        expect(text).toMatch(/Navy Cap Booster 400 761 12M LP per week Deep/)
        expect(text).toContain('Sold in Jita 202M')
        expect(text).toContain('LP store −100M')
        expect(text).toContain('Items to buy −13M')
        expect(text).toContain('Sales tax −6.8M')
        expect(text).toContain('You make 76M ISK')
        expect(text).toContain('ISK required 113M ISK')
        expect(text).toContain('Each trade 1,000 LP and 1M ISK')
        expect(text).toContain('Sold last week 248,502')
        expect(text).toContain('Usual week 330,931')
    })

    test('hides tags, blueprints and useless offers until the filters say otherwise', async () => {
        await render(OffersPartial, {})
        expect(offers_api).toHaveBeenLastCalledWith(expect.objectContaining({
            exclude_tags: '1', exclude_blueprints: '1', exclude_useless_offers: '1', exclude_skins: '1',
            exclude_below_set_lp_price: undefined, side: 'buy', ordering: '-conversion_buy',
        }))
        await render(OffersPartial, { filters: '1', side: 'sell', exclude_below_set_lp_price: '1' })
        expect(offers_api).toHaveBeenLastCalledWith(expect.objectContaining({
            exclude_tags: undefined, exclude_blueprints: undefined, exclude_useless_offers: undefined, exclude_skins: undefined,
            exclude_below_set_lp_price: '1', side: 'sell', ordering: '-conversion_sell',
        }))
    })

    test('leaves out the costs the filters untick', async () => {
        const { text } = await render(OffersPartial, { filters: '1', lp: '100000' })
        expect(text).not.toContain('Courier')
        expect(text).not.toContain('Sales tax')
    })

    test('keeps the sort direction when the price side changes', async () => {
        const { html } = await render(OffersPartial, { ordering: 'conversion_buy', side: 'avg_7d' })
        expect(offers_api).toHaveBeenLastCalledWith(expect.objectContaining({ ordering: 'conversion_avg_7d' }))
        expect(html).toMatch(/aria-sort="ascending"[\s\S]*ISK per LP/)
    })

    test('sorts by LP per week', async () => {
        const quiet = { ...booster, offer_id: 8, type_name: 'Quiet', volume_7d: 100 }
        serve([quiet, booster])
        const { text } = await render(OffersPartial, { ordering: '-weekly_lp' })
        expect(text.indexOf('Navy Cap Booster 400')).toBeLessThan(text.indexOf('Quiet'))
    })

    test('shows 50 offers, then more', async () => {
        serve(Array.from({ length: 60 }, (_, index) => ({ ...booster, offer_id: index + 1 })))
        const first = await render(OffersPartial, {})
        expect(first.html.match(/id="loyalty-offer-detail-/g)).toHaveLength(50)
        expect(first.html).toContain('limit=100')
        const all = await render(OffersPartial, { limit: '100' })
        expect(all.html.match(/id="loyalty-offer-detail-/g)).toHaveLength(60)
        expect(all.text).not.toContain('Show more')
    })

    test('says so when an offer has no price, or none match', async () => {
        serve([{ ...booster, jita_buy: null, conversion_isk_per_lp_buy: null }])
        expect((await render(OffersPartial, {})).text).toContain('No Jita price for this item yet.')
        serve([])
        expect((await render(OffersPartial, { q: 'zzz' })).text).toContain('No offers match.')
    })
})

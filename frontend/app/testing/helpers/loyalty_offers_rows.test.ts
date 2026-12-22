import { describe, expect, it } from 'vitest'
import { loyalty_offer as offer } from './fixtures/loyalty_offers'

import {
    api_offer_ordering,
    offer_depth,
    offer_lp_waterfall,
    offer_row_figures,
    offer_trade_breakdown,
    offer_usual_week_units,
    offer_weekly_lp,
    offer_weekly_units,
    sort_offers_by_weekly_lp,
} from '@helpers/loyalty_offers_rows'

/** Live numbers for Navy Cap Booster 400 ×20 (Oct 2026). */
const cap_booster = offer({
    type_name: 'Navy Cap Booster 400',
    lp_cost: 1000,
    isk_cost: 1_000_000,
    quantity: 20,
    required_items_summary: 'Cap Booster 400 x20',
    other_cost: 129_920,
    input_cost_isk: 1_129_920,
    input_freight_isk: 3898,
    jita_buy: 100_800,
    conversion_isk_per_lp_buy: 753.762,
    volume_7d: 298_642,
    volume_30d: 1_418_276,
})

describe('offer_row_figures', () => {
    it('matches the cap booster sanity numbers', () => {
        const row = offer_row_figures(cap_booster, 'buy', true, true)
        expect(row.net_isk_per_lp).toBeCloseTo(753.762)
        expect(row.depth).toBe('deep')
    })
})

describe('offer_lp_waterfall', () => {
    it('walks gross Jita value down to net', () => {
        const fall = offer_lp_waterfall(cap_booster, 'buy', {
            include_freight: true,
            include_sales_tax: true,
        })
        expect(fall.gross_isk_per_lp).toBeCloseTo(2016)
        expect(fall.costs.map((c) => c.key)).toEqual([
            'store_isk',
            'required_items',
            'freight_in',
            'sales_tax',
            'freight_out',
        ])
        expect(fall.costs[0].isk_per_lp).toBeCloseTo(1000)
        expect(fall.costs[1].isk_per_lp).toBeCloseTo(129.92)
        const sum = fall.costs.reduce((total, c) => total + c.isk_per_lp, 0)
        expect((fall.gross_isk_per_lp ?? 0) - sum).toBeCloseTo(fall.net_isk_per_lp ?? 0, 1)
    })

    it('drops costs switched off and adds them back into net', () => {
        const fall = offer_lp_waterfall(cap_booster, 'buy', {
            include_freight: false,
            include_sales_tax: false,
        })
        expect(fall.costs.map((c) => c.key)).toEqual(['store_isk', 'required_items'])
        expect(fall.net_isk_per_lp).toBeCloseTo(2016 - 1000 - 129.92, 0)
    })
})

describe('weekly volume', () => {
    it('counts on the lower of last week and the usual week', () => {
        expect(offer_usual_week_units(offer({ volume_30d: 300 }))).toBe(70)
        expect(offer_weekly_units(offer({ volume_7d: 500, volume_30d: 300 }))).toBe(70)
        expect(offer_weekly_units(offer({ volume_7d: 20, volume_30d: 300 }))).toBe(20)
    })

    it('uses the one it has, or nothing', () => {
        expect(offer_weekly_units(offer({ volume_7d: 500, volume_30d: null }))).toBe(500)
        expect(offer_weekly_units(offer({ volume_7d: null, volume_30d: 300 }))).toBe(70)
        expect(offer_weekly_units(offer({ volume_7d: null, volume_30d: null }))).toBe(0)
        expect(offer_usual_week_units(offer({ volume_30d: null }))).toBeNull()
    })

    it('turns units into LP and buckets them', () => {
        expect(offer_weekly_lp(cap_booster)).toBe(14_933_000)
        expect(offer_depth(499_999)).toBe('thin')
        expect(offer_depth(500_000)).toBe('steady')
        expect(offer_depth(5_000_000)).toBe('steady')
        expect(offer_depth(5_000_001)).toBe('deep')
    })
})

describe('orderings', () => {
    const busy = offer({ offer_id: 1, volume_7d: 10, volume_30d: null })
    const quiet = offer({ offer_id: 2, volume_7d: 5, volume_30d: null })

    it('sorts by weekly LP either way', () => {
        expect(sort_offers_by_weekly_lp([busy, quiet], 'weekly_lp').map((o) => o.offer_id)).toEqual([2, 1])
        expect(sort_offers_by_weekly_lp([quiet, busy], '-weekly_lp').map((o) => o.offer_id)).toEqual([1, 2])
    })

    it('passes API orderings through', () => {
        const offers = [quiet, busy]
        expect(sort_offers_by_weekly_lp(offers, '-conversion_buy')).toBe(offers)
        expect(api_offer_ordering('-conversion_buy', 'buy')).toBe('-conversion_buy')
        expect(api_offer_ordering('-weekly_lp', 'sell')).toBe('-conversion_sell')
    })
})

describe('offer_trade_breakdown', () => {
    const all_costs = { include_freight: true, include_sales_tax: true }

    it('covers the whole trades the LP pays for', () => {
        const trade = offer_trade_breakdown(cap_booster, 'buy', all_costs, 100_900)
        expect(trade.trades).toBe(100)
        expect(trade.lp).toBe(100_000)
        expect(trade.sold_isk).toBeCloseTo(201_600_000)
        expect(trade.store_isk).toBe(100_000_000)
        expect(trade.items_isk).toBe(12_992_000)
        expect(trade.required_isk).toBe(112_992_000)
        expect(trade.net_isk).toBeCloseTo(75_376_200)
        const costs = trade.store_isk + trade.items_isk + trade.courier_isk + trade.sales_tax_isk
        expect((trade.sold_isk ?? 0) - costs).toBeCloseTo(trade.net_isk ?? 0, -4)
    })

    it('shows one trade when the LP is short of it', () => {
        expect(offer_trade_breakdown(cap_booster, 'buy', all_costs, 0)).toMatchObject({ trades: 1, lp: 1000 })
    })

    it('leaves out costs that are switched off', () => {
        const trade = offer_trade_breakdown(cap_booster, 'buy', { include_freight: false, include_sales_tax: false }, 1000)
        expect(trade.courier_isk).toBe(0)
        expect(trade.sales_tax_isk).toBe(0)
        expect(trade.net_isk).toBeCloseTo(886_080, -2)
    })

    it('has no result without a price', () => {
        const trade = offer_trade_breakdown(offer({ conversion_isk_per_lp_buy: null }), 'buy', all_costs, 1000)
        expect(trade.sold_isk).toBeNull()
        expect(trade.net_isk).toBeNull()
    })
})

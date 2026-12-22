import { describe, expect, it } from 'vitest'

import type { LoyaltyCurrency, LoyaltyOffer } from '@dtypes/api.minmatar.org'
import {
    MILITIAS,
    buyback_offer,
    militia_from_param,
    parse_lp,
    plan_conversion,
    shopping_list,
    type ConvertPlan,
} from '@helpers/loyalty_convert'
import { loyalty_offer } from './fixtures/loyalty_offers'

/** A deep offer: 1,000 LP and 1M ISK for one item that sells 100,000 a week. */
function deep_offer(overrides: Partial<LoyaltyOffer> = {}): LoyaltyOffer {
    return loyalty_offer({
        isk_cost: 1_000_000,
        input_cost_isk: 1_000_000,
        jita_buy: 2_000_000,
        conversion_isk_per_lp_buy: 700,
        volume_7d: 100_000,
        volume_30d: null,
        ...overrides,
    })
}

function plan_of(offers: LoyaltyOffer[], lp: number): ConvertPlan {
    const result = plan_conversion(offers, lp)
    if (result.status !== 'plan') throw new Error(`no plan: ${result.status}`)
    return result.plan
}

// Tribal Liberation Force, Dec 2026: the offers and figures on the approved design (#3749).
const cap_booster = (size: number, overrides: Partial<LoyaltyOffer>) => deep_offer({
    offer_id: size,
    type_id: size,
    type_name: `Navy Cap Booster ${size}`,
    quantity: 20,
    required_items: [{ type_id: size + 1, name: `Cap Booster ${size}`, quantity: 20 }],
    ...overrides,
})
const NAVY_400 = cap_booster(400, {
    lp_cost: 1000, isk_cost: 1_000_000, input_cost_isk: 1_130_000,
    conversion_isk_per_lp_buy: 761, volume_7d: 248_502, volume_30d: 1_418_276,
})

describe('plan_conversion', () => {
    it('puts 100,000 LP into the best deep offer', () => {
        const plan = plan_of([NAVY_400], 100_000)
        expect(plan.trades).toEqual([{ type_id: 400, name: 'Navy Cap Booster 400', quantity: 2000, lp: 100_000 }])
        expect(plan.buy).toEqual([{ type_id: 401, name: 'Cap Booster 400', quantity: 2000 }])
        expect(plan.make_isk).toBe(76_100_000)
        expect(plan.need_isk).toBe(113_000_000)
        expect(plan.buy_isk).toBe(13_000_000)
        expect(plan.trade_isk).toBe(100_000_000)
        expect(plan.sell_isk).toBe(189_100_000)
        expect(plan.leftover_lp).toBe(0)
    })

    it('adds the next item once one reaches a tenth of its weekly sales', () => {
        const first = deep_offer({ offer_id: 1, type_name: 'First', conversion_isk_per_lp_buy: 800, volume_7d: 20_000 })
        const second = deep_offer({ offer_id: 2, type_name: 'Second', conversion_isk_per_lp_buy: 700, volume_7d: 20_000 })
        const plan = plan_of([second, first], 3_000_000)
        // 10% of 20,000 is 2,000 trades, so 2M LP.
        expect(plan.trades.map(({ name, lp }) => [name, lp])).toEqual([['First', 2_000_000], ['Second', 1_000_000]])
        expect(plan.make_isk).toBe(2_000_000 * 800 + 1_000_000 * 700)
    })

    it('picks what earns the most for this much LP, not the best rate', () => {
        const best_rate = deep_offer({ offer_id: 1, type_name: 'Best rate', conversion_isk_per_lp_buy: 800, volume_7d: 6_000 })
        const more_room = deep_offer({ offer_id: 2, type_name: 'More room', conversion_isk_per_lp_buy: 700, volume_7d: 100_000 })
        expect(plan_of([best_rate, more_room], 3_000_000).trades[0].name).toBe('More room')
    })

    it('counts on the lower of last week and the usual week', () => {
        const plan = plan_of([deep_offer({ volume_7d: 100_000, volume_30d: 60_000 })], 50_000_000)
        expect(plan.lp).toBe(1_400_000)
    })

    it('skips an extra item under 3% of the LP and says what is left', () => {
        const big = deep_offer({ offer_id: 1, type_name: 'Big', volume_7d: 100_000 })
        const small = deep_offer({ offer_id: 2, type_name: 'Small', volume_7d: 100_000, conversion_isk_per_lp_buy: 600 })
        const plan = plan_of([big, small], 10_200_000)
        expect(plan.trades.map(({ name }) => name)).toEqual(['Big'])
        expect(plan.leftover_lp).toBe(200_000)
        expect(plan_of([big, small], 10_400_000).trades).toHaveLength(2)
    })

    it('stays quiet about LP too small for another trade', () => {
        expect(plan_of([deep_offer()], 100_900)).toMatchObject({ lp: 100_000, leftover_lp: 0 })
    })

    it('keeps LP that no item has room for', () => {
        expect(plan_of([deep_offer({ volume_7d: 10_000 })], 5_000_000)).toMatchObject({ lp: 1_000_000, leftover_lp: 4_000_000 })
    })

    it('has nothing to buy when the store asks for no items', () => {
        const plan = plan_of([deep_offer()], 100_000)
        expect(plan.buy).toEqual([])
        expect(plan.buy_isk).toBe(0)
    })

    it('adds up an item two trades both need', () => {
        const required_items = [{ type_id: 34, name: 'Tritanium', quantity: 10 }]
        const offers = [1, 2].map((offer_id) => deep_offer({ offer_id, type_id: offer_id, volume_7d: 10_000, required_items }))
        expect(plan_of(offers, 2_000_000).buy).toEqual([{ type_id: 34, name: 'Tritanium', quantity: 20_000 }])
    })

    it('leaves out thin offers, blueprints and offers that lose ISK', () => {
        const offers = [
            deep_offer({ volume_7d: 5_000 }),
            deep_offer({ kind: 'blueprint' }),
            deep_offer({ conversion_isk_per_lp_buy: -5 }),
        ]
        expect(plan_conversion(offers, 100_000)).toEqual({ status: 'nothing_sells' })
    })

    it('tells a store without prices from one where nothing sells', () => {
        expect(plan_conversion([deep_offer({ jita_buy: null, conversion_isk_per_lp_buy: null })], 100_000)).toEqual({ status: 'no_prices' })
        expect(plan_conversion([], 100_000)).toEqual({ status: 'no_prices' })
    })

    it('asks for enough LP for the cheapest trade', () => {
        const offers = [deep_offer({ lp_cost: 5000 }), deep_offer({ lp_cost: 2000 })]
        expect(plan_conversion(offers, 1999)).toEqual({ status: 'too_little', min_lp: 2000 })
        expect(plan_conversion(offers, 2000).status).toBe('plan')
    })
})

describe('parse_lp', () => {
    it('reads what the field sends', () => {
        expect(parse_lp('5,000,000')).toBe(5_000_000)
        expect(parse_lp('')).toBe(0)
        expect(parse_lp(null)).toBe(0)
        expect(parse_lp('abc')).toBe(0)
        expect(parse_lp('9'.repeat(400))).toBe(Number.MAX_SAFE_INTEGER)
    })
})

describe('militia_from_param', () => {
    it('falls back to our militia', () => {
        expect(militia_from_param('1000179').trade_system).toBe('Mehatoor')
        expect(militia_from_param(null)).toBe(MILITIAS[0])
        expect(militia_from_param('1')).toBe(MILITIAS[0])
    })
})

describe('shopping_list', () => {
    it('is multibuy text', () => {
        expect(shopping_list([
            { type_id: 1, name: 'Cap Booster 400', quantity: 9880 },
            { type_id: 2, name: 'Cap Booster 800', quantity: 14420 },
        ])).toBe('Cap Booster 400 9880\nCap Booster 800 14420')
    })
})

describe('buyback_offer', () => {
    const currency = { corporation_id: 1000182, allow_sell: true, default_isk_per_lp: 700 } as LoyaltyCurrency

    it('offers what one order takes', () => {
        expect(buyback_offer(currency, 100_000)).toEqual({ lp: 100_000, isk: 70_000_000 })
        expect(buyback_offer(currency, 199_999)).toEqual({ lp: 100_000, isk: 70_000_000 })
        expect(buyback_offer(currency, 5_000_000)).toEqual({ lp: 2_500_000, isk: 1_750_000_000 })
    })

    it('is off for less than one step, other militias and a closed buyback', () => {
        expect(buyback_offer(currency, 99_999)).toBeNull()
        expect(buyback_offer({ ...currency, corporation_id: 1000179 }, 100_000)).toBeNull()
        expect(buyback_offer({ ...currency, allow_sell: false }, 100_000)).toBeNull()
        expect(buyback_offer(null, 100_000)).toBeNull()
    })
})

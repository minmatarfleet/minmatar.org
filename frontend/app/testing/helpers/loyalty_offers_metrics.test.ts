import { describe, expect, it } from 'vitest'
import { loyalty_offer as offer } from './fixtures/loyalty_offers'

import {
    conversion_for_side,
    offer_lp_for_volume,
    sort_loyalty_offers,
} from '@helpers/loyalty_offers_metrics'

describe('offer_lp_for_volume', () => {
    it('ceil-packs volume into LP cost', () => {
        expect(offer_lp_for_volume(offer({ quantity: 3, lp_cost: 1000 }), 10))
            .toBe(4000)
    })

    it('returns 0 for missing volume', () => {
        expect(offer_lp_for_volume(offer({}), null)).toBe(0)
    })
})

describe('conversion_for_side', () => {
    it('returns API net when freight is included', () => {
        expect(conversion_for_side(
            offer({ conversion_isk_per_lp_buy: 1200 }),
            'buy',
            true,
        )).toBe(1200)
    })

    it('adds freight when excluded', () => {
        expect(conversion_for_side(
            offer({
                lp_cost: 100_000,
                jita_buy: 200_000_000,
                input_freight_isk: 1_500_000,
                conversion_isk_per_lp_buy: 1200,
            }),
            'buy',
            false,
        )).toBe(1275)
    })

    it('adds sales tax when excluded', () => {
        expect(conversion_for_side(
            offer({
                lp_cost: 100_000,
                jita_buy: 200_000_000,
                input_freight_isk: 0,
                conversion_isk_per_lp_buy: 1200,
            }),
            'buy',
            true,
            false,
        )).toBeCloseTo(1267.4, 5)
    })
})

describe('sort_loyalty_offers', () => {
    it('re-sorts by conversion without freight when freight is excluded', () => {
        const high_freight = offer({
            offer_id: 1,
            lp_cost: 100_000,
            jita_buy: 100_000_000,
            input_freight_isk: 17_000_000,
            conversion_isk_per_lp_buy: 900,
            // without freight: 900 + 170 input + 30 output = 1100
        })
        const low_freight = offer({
            offer_id: 2,
            lp_cost: 100_000,
            jita_buy: 100_000_000,
            input_freight_isk: 0,
            conversion_isk_per_lp_buy: 1000,
            // without freight: 1000 + 30 output = 1030
        })
        // API order by freight-inclusive buy conversion: 1000 then 900
        const api_order = [low_freight, high_freight]
        expect(sort_loyalty_offers(
            api_order,
            '-conversion_buy',
            'buy',
            true,
        ).map((o) => o.offer_id)).toEqual([2, 1])
        expect(sort_loyalty_offers(
            api_order,
            '-conversion_buy',
            'buy',
            false,
        ).map((o) => o.offer_id)).toEqual([1, 2])
    })
})


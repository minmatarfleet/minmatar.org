import type { LoyaltyOffer } from '@dtypes/api.minmatar.org'
import { with_api_costs } from './loyalty_api_costs'

/** An LP store offer as the API serves it, with the tax and freight for its prices. */
export function loyalty_offer(overrides: Partial<LoyaltyOffer> = {}): LoyaltyOffer {
    return with_api_costs({
        offer_id: 1,
        corporation_id: 1000182,
        type_id: 1,
        type_name: 'Test',
        currency_name: 'TLIB',
        lp_cost: 1000,
        isk_cost: 0,
        ak_cost: 0,
        quantity: 1,
        required_items_summary: '',
        required_items: [],
        other_cost: null,
        input_cost_isk: null,
        input_freight_isk: null,
        jita_sell: null,
        jita_buy: null,
        jita_avg_7d: null,
        conversion_isk_per_lp_sell: 1000,
        conversion_isk_per_lp_buy: 900,
        conversion_isk_per_lp_avg_7d: 950,
        volume_1d: null,
        volume_7d: 10,
        volume_30d: 40,
        kind: 'input',
        updated_at: '2026-08-05T00:00:00Z',
        ...overrides,
    })
}

// Fixtures for the Freight discount code stories. Typed with the API types so
// `npm run check` fails when the API or the props change. All sample data.
import type { FreightDiscountCode, FreightDiscountCodeDetail } from '@dtypes/api.minmatar.org'

export const winter_code: FreightDiscountCode = {
    code_id: 1,
    code: 'WINTER20',
    percent: 20,
    last_day: '2026-12-31',
    all_routes: true,
    routes: [],
    active: true,
    status: 'active',
    created_by: 'Chief A',
    created_at: '2026-12-01T12:00:00Z',
    quotes: 14,
    contracts: 9,
}

export const route_code: FreightDiscountCode = {
    ...winter_code,
    code_id: 2,
    code: 'HUOLA25',
    percent: 25,
    all_routes: false,
    routes: [{ route_id: 12, origin: 'Jita', destination: 'Amamake' }],
    active: false,
    status: 'off',
}

export const expired_code: FreightDiscountCode = {
    ...winter_code,
    code_id: 3,
    code: 'AUTUMN15',
    percent: 15,
    last_day: '2026-11-30',
    status: 'expired',
}

export const winter_code_detail: FreightDiscountCodeDetail = {
    code: winter_code,
    delivered_discount: 45_000_000,
    history: [
        { action: 'last_day', user: 'Chief A', old_last_day: '2026-12-15', new_last_day: '2026-12-31', created_at: '2026-12-01T20:15:00Z' },
        { action: 'created', user: 'Chief A', old_last_day: null, new_last_day: '2026-12-15', created_at: '2026-12-01T12:00:00Z' },
    ],
    contracts: [
        {
            kind: 'standard',
            contract_id: 1,
            status: 'finished',
            start_location_name: 'Jita',
            end_location_name: 'Huola',
            volume: 100_000,
            collateral: 1_000_000_000,
            reward: 180_000_000,
            date_issued: '2026-12-04T10:00:00Z',
            date_completed: '2026-12-05T10:00:00Z',
            date_expired: null,
            issuer_id: 90000001,
            issuer_character_name: 'Pilot E',
            issuer_name: null,
            completed_by_id: null,
            completed_by_character_name: null,
            updated_at: null,
            reward_check: 'correct',
            expected_reward: 180_000_000,
            discount: 45_000_000,
        },
    ],
}

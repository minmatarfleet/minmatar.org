import { describe, expect, it } from 'vitest'
import {
    freight_in_view,
    read_freight_pricing,
    read_freight_pricing_settings,
    freight_system_names,
    isk_input_text,
    loyalty_in_view,
    loyalty_orders_key,
    parse_isk,
    percent_to_share,
    share_to_percent,
} from '@helpers/market_settings'

describe('parse_isk', () => {
    it('reads short and long amounts', () => {
        expect(parse_isk('95m')).toBe(95_000_000)
        expect(parse_isk('5B')).toBe(5_000_000_000)
        expect(parse_isk('1.25b')).toBe(1_250_000_000)
        expect(parse_isk('350,000')).toBe(350_000)
        expect(parse_isk('95 000 000')).toBe(95_000_000)
        expect(parse_isk('40M ISK')).toBe(40_000_000)
        expect(parse_isk('350k')).toBe(350_000)
        expect(parse_isk('.5m')).toBe(500_000)
    })

    it('is null when empty and NaN when not an amount', () => {
        expect(parse_isk('')).toBeNull()
        expect(parse_isk('  ')).toBeNull()
        expect(parse_isk(null)).toBeNull()
        expect(parse_isk('lots')).toBeNaN()
        expect(parse_isk('5x')).toBeNaN()
        expect(parse_isk('-5m')).toBeNaN()
    })
})

describe('isk_input_text', () => {
    it('writes the short form a manager types back', () => {
        expect(isk_input_text(95_000_000)).toBe('95M')
        expect(isk_input_text(5_000_000_000)).toBe('5B')
        expect(isk_input_text(1_250_000)).toBe('1.25M')
        expect(isk_input_text(1_234_567)).toBe('1,234,567')
        expect(isk_input_text(350_000)).toBe('350,000')
        expect(isk_input_text(null)).toBe('')
    })

    it('round-trips through parse_isk', () => {
        for (const value of [95_000_000, 5_000_000_000, 1_234_567, 0, 40_500_000])
            expect(parse_isk(isk_input_text(value))).toBe(value)
    })
})

describe('percentages', () => {
    it('converts shares to boxes and back', () => {
        expect(share_to_percent(0.012)).toBe('1.2')
        expect(share_to_percent(0.85)).toBe('85')
        expect(percent_to_share('1.2')).toBe(0.012)
        expect(percent_to_share('85%')).toBe(0.85)
        expect(percent_to_share('0.125')).toBe(0.00125)
        expect(percent_to_share('')).toBeNull()
    })
})

describe('views', () => {
    const corp = (express: number | null, accounts: boolean[]) => ({
        express_isk_per_lp: express,
        accounts: accounts.map((is_active) => ({ is_active })),
    }) as any

    it('filters LP corps', () => {
        expect(loyalty_in_view('express', corp(900, []))).toBe(true)
        expect(loyalty_in_view('express', corp(null, []))).toBe(false)
        expect(loyalty_in_view('no_accounts', corp(null, [false]))).toBe(true)
        expect(loyalty_in_view('no_accounts', { ...corp(null, []), active_account_count: 2 })).toBe(false)
        expect(loyalty_in_view('all', corp(null, []))).toBe(true)
    })

    it('names the orders a desk takes', () => {
        expect(loyalty_orders_key({ allow_buy: true, allow_sell: true })).toBe('both')
        expect(loyalty_orders_key({ allow_buy: false, allow_sell: true })).toBe('sell')
        expect(loyalty_orders_key({ allow_buy: false, allow_sell: false })).toBe('none')
    })

    it('filters freight routes', () => {
        const route = (active: boolean, fee_never_applies: boolean) => ({ active, fee_never_applies }) as any
        expect(freight_in_view('live', route(true, false))).toBe(true)
        expect(freight_in_view('retired', route(true, false))).toBe(false)
        expect(freight_in_view('fee_never', route(true, true))).toBe(true)
        expect(freight_in_view('fee_never', route(true, false))).toBe(false)
    })
})

describe('read_freight_pricing', () => {
    const form = (values: Record<string, string>) => {
        const data = new FormData()
        for (const [name, value] of Object.entries(values)) data.set(name, value)
        return data
    }

    it('reads short ISK into the API units', () => {
        expect(read_freight_pricing(form({
            route_type: 'fixed', fixed_fee: '95M', xl_fee: '40m', max_m3: '350k', max_collateral: '5b', collateral_percent: '1.2',
        }))).toEqual({
            pricing: {
                route_type: 'fixed', isk_per_m3: 0, collateral_modifier: 0.012,
                fixed_fee_millions: 95, xl_fee_millions: 40, max_m3: 350_000, max_collateral: 5_000_000_000,
                min_fee_millions: 0, alliance_isk_per_m3: null, alliance_free_collateral: null,
                alliance_collateral_modifier: null,
            },
        })
    })

    it('leaves empty caps empty and names the first bad box', () => {
        const read = read_freight_pricing(form({ route_type: 'rate', isk_per_m3: '420' }))
        expect('pricing' in read && read.pricing.max_m3).toBeNull()
        expect(read_freight_pricing(form({ fixed_fee: 'lots' }))).toEqual({ invalid: 'fixed_fee' })
        expect(read_freight_pricing(form({ collateral_percent: 'x' }))).toEqual({ invalid: 'collateral_percent' })
        expect(read_freight_pricing(form({ alliance_collateral_percent: 'x' }))).toEqual({ invalid: 'alliance_collateral_percent' })
    })

    it('reads the alliance terms and the minimum fee', () => {
        const read = read_freight_pricing(form({
            route_type: 'rate', isk_per_m3: '400', alliance_isk_per_m3: '250', min_fee: '25M',
            alliance_free_collateral: '5b', alliance_collateral_percent: '0.5',
        }))
        expect('pricing' in read && read.pricing).toMatchObject({
            isk_per_m3: 400,
            alliance_isk_per_m3: 250,
            min_fee_millions: 25,
            alliance_free_collateral: 5_000_000_000,
            alliance_collateral_modifier: 0.005,
        })
    })
})

describe('read_freight_pricing_settings', () => {
    const form = (values: Record<string, string>) => {
        const data = new FormData()
        for (const [name, value] of Object.entries(values)) data.set(name, value)
        return data
    }
    const valid = {
        jfc_level: '4', jf_level: '4', jdc_level: '5',
        cyno_fee_millions: '7.5', highsec_gate_fee_millions: '10', hauler_pay_millions: '25', min_fee_millions: '15',
        alliance_core_collateral_modifier: '0.5', alliance_freeform_collateral_modifier: '0.5',
        public_collateral_modifier: '1', highsec_collateral_modifier: '1', pushx_target_discount: '30',
        base_fuel_per_ly: '10,000', capacity_m3: '350k', alliance_core_free_collateral: '5b',
        public_max_collateral: '10B', alliance_max_collateral: '',
        charge_return_leg: 'on',
    }

    it('reads every box into API units', () => {
        expect(read_freight_pricing_settings(form(valid))).toEqual({
            patch: {
                jfc_level: 4, jf_level: 4, jdc_level: 5,
                cyno_fee_millions: 7.5, highsec_gate_fee_millions: 10, hauler_pay_millions: 25, min_fee_millions: 15,
                alliance_core_collateral_modifier: 0.005, alliance_freeform_collateral_modifier: 0.005,
                public_collateral_modifier: 0.01, highsec_collateral_modifier: 0.01, pushx_target_discount: 0.3,
                base_fuel_per_ly: 10_000, capacity_m3: 350_000, alliance_core_free_collateral: 5_000_000_000,
                public_max_collateral: 10_000_000_000, alliance_max_collateral: null,
                charge_return_leg: true,
            },
        })
    })

    it('names the first bad box', () => {
        expect(read_freight_pricing_settings(form({ ...valid, jdc_level: '6' }))).toEqual({ invalid: 'jdc_level' })
        expect(read_freight_pricing_settings(form({ ...valid, cyno_fee_millions: 'lots' }))).toEqual({ invalid: 'cyno_fee_millions' })
        expect(read_freight_pricing_settings(form({ ...valid, public_max_collateral: 'many' }))).toEqual({ invalid: 'public_max_collateral' })
    })
})

describe('freight_system_names', () => {
    it('splits pasted names on lines and commas', () => {
        expect(freight_system_names('Amamake\nHuola, Assah\n\n  Auga ')).toEqual(['Amamake', 'Huola', 'Assah', 'Auga'])
    })
})

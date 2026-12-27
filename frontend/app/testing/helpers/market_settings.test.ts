import { buyback_summaries, type BuybackEditorSettings } from '@helpers/market_settings'
import { i18n } from '@helpers/i18n'
import { describe, expect, it } from 'vitest'
import {
    freight_freeform_above,
    freight_lanes,
    freight_lanes_in_view,
    freight_preview_lane,
    freight_preview_lanes,
    parse_millions,
    read_freight_pricing,
    read_freight_pricing_settings,
    freight_system_names,
    isk_input_text,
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

    it('reads a decimal comma as a decimal point (#3451)', () => {
        expect(parse_isk('1,5b')).toBe(1_500_000_000)
        expect(parse_isk('2,25m')).toBe(2_250_000)
        expect(parse_isk('1,234,567')).toBe(1_234_567)
        expect(parse_isk('1,5,0')).toBeNaN()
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

describe('freight lanes', () => {
    const place = (location_id: number, short_name: string, solar_system_id: number) => ({ location_id, name: short_name, short_name, solar_system_id, solar_system_name: short_name })
    const jita = place(1, 'Jita', 30000142)
    const amamake = place(2, 'Amamake', 30002537)
    const huola = place(3, 'Huola', 30003067)
    const route = (route_id: number, origin: any, destination: any, over: Record<string, unknown> = {}) => ({
        route_id, origin, destination, route_type: 'rate', isk_per_m3: 400, alliance_isk_per_m3: 250,
        collateral_modifier: 0.01, fixed_fee_millions: 0, xl_fee_millions: 0, max_m3: null, max_collateral: null,
        min_fee_millions: 25, expiration_days: 7, days_to_complete: 3, active: true, shadow_contracts: false,
        freeform_full_load: 104_400_000, ...over,
    }) as any
    const routes = [
        route(1, jita, amamake),
        route(2, amamake, jita),
        route(3, jita, huola, { isk_per_m3: 450 }),
        route(4, huola, jita, { isk_per_m3: 500, active: false }),
        route(5, amamake, huola, { freeform_full_load: null, shadow_contracts: true }),
    ]
    const lanes = freight_lanes(routes, 350_000)

    it('pairs both directions into one lane', () => {
        expect(lanes.map((lane) => lane.routes.map((r) => r.route_id))).toEqual([[1, 2], [3, 4], [5]])
        expect(lanes.map((lane) => [lane.two_way, lane.same])).toEqual([[true, true], [true, false], [false, false]])
        expect(lanes[2].shadow).toBe(true)
    })

    it('never edits a live and a switched-off direction as one', () => {
        const [lane] = freight_lanes([route(1, jita, amamake), route(2, amamake, jita, { active: false })], 1_000_000)
        expect([lane.two_way, lane.same]).toEqual([true, false])
    })

    it('flags lanes where a freeform full load is cheaper before the freighter is full', () => {
        expect(freight_freeform_above({ route_type: 'rate', isk_per_m3: 450, freeform_full_load: 104_400_000 }, 350_000)).toBe(232_000)
        expect(freight_freeform_above({ route_type: 'rate', isk_per_m3: 150, freeform_full_load: 104_400_000 }, 350_000)).toBeNull()
        expect(freight_freeform_above({ route_type: 'fixed', isk_per_m3: 0, freeform_full_load: 1 }, 350_000)).toBeNull()
        expect(lanes.map((lane) => lane.freeform_above)).toEqual([261_000, 209_000, null])
        expect(lanes.map((lane) => lane.needs_look)).toEqual([true, true, false])
    })

    it('filters lanes by view and search', () => {
        const ids = (view: any, q = '') => freight_lanes_in_view(lanes, view, q).map((lane) => lane.routes.map((r) => r.route_id))
        expect(ids('live')).toEqual([[1, 2], [3], [5]])
        expect(ids('off')).toEqual([[4]])
        expect(ids('all', 'huola')).toEqual([[3, 4], [5]])
        expect(ids('look')).toEqual([[1, 2], [3, 4]])
    })

    it('lists one preview lane per pair of systems, Jita → Huola by default', () => {
        const preview = freight_preview_lanes(routes)
        expect(preview.map((lane) => lane.label)).toEqual(['Jita → Amamake', 'Amamake → Jita', 'Jita → Huola', 'Huola → Jita', 'Amamake → Huola'])
        expect(freight_preview_lane(preview, null)?.value).toBe('30000142-30003067')
        expect(freight_preview_lane(preview, '30002537-30000142')?.label).toBe('Amamake → Jita')
        expect(freight_preview_lane([], null)).toBeNull()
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
                min_fee_millions: 0, alliance_isk_per_m3: null,
            },
        })
    })

    it('leaves empty caps empty and names the first bad box', () => {
        const read = read_freight_pricing(form({ route_type: 'rate', isk_per_m3: '420' }))
        expect('pricing' in read && read.pricing.max_m3).toBeNull()
        expect(read_freight_pricing(form({ fixed_fee: 'lots' }))).toEqual({ invalid: 'fixed_fee' })
        expect(read_freight_pricing(form({ collateral_percent: 'x' }))).toEqual({ invalid: 'collateral_percent' })
    })

    it('reads the minimum fee', () => {
        const read = read_freight_pricing(form({ route_type: 'rate', isk_per_m3: '400', min_fee: '25M', alliance_isk_per_m3: '250' }))
        expect('pricing' in read && read.pricing).toMatchObject({ isk_per_m3: 400, min_fee_millions: 25, alliance_isk_per_m3: 250 })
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
        cyno_fee_millions: '7.5', highsec_gate_fee_millions: '10', hauler_pay_millions: '25',
        express_fee_millions: '150', express_expiration_days: '1', express_days_to_complete: '1',
        corporation_collateral_modifier: '0.5', standard_collateral_modifier: '1',
        highsec_collateral_modifier: '1',
        base_fuel_per_ly: '10,000', capacity_m3: '350k', corporation_free_collateral: '5b',
        standard_max_collateral: '',
        charge_return_leg: 'on',
        pushx_base_millions: '200M', pushx_per_system_millions: '100',
        pushx_express_millions: '200M', blackfrog_express_millions: '0',
        blackfrog_1jump_1b_millions: '250M', blackfrog_1jump_4b_millions: '325M', blackfrog_1jump_10b_millions: '450M',
        blackfrog_2jump_1b_millions: '375M', blackfrog_2jump_4b_millions: '450M', blackfrog_2jump_10b_millions: '575M',
        blackfrog_max_m3: '340,000',
    }

    it('reads every box into API units', () => {
        expect(read_freight_pricing_settings(form(valid))).toEqual({
            patch: {
                jfc_level: 4, jf_level: 4, jdc_level: 5,
                cyno_fee_millions: 7.5, highsec_gate_fee_millions: 10, hauler_pay_millions: 25,
                express_fee_millions: 150, express_expiration_days: 1, express_days_to_complete: 1,
                corporation_collateral_modifier: 0.005, standard_collateral_modifier: 0.01,
                highsec_collateral_modifier: 0.01,
                base_fuel_per_ly: 10_000, capacity_m3: 350_000, corporation_free_collateral: 5_000_000_000,
                standard_max_collateral: null,
                charge_return_leg: true,
                show_savings: false,
                pushx_base_millions: 200, pushx_per_system_millions: 100,
                pushx_express_millions: 200, blackfrog_express_millions: 0,
                blackfrog_1jump_1b_millions: 250, blackfrog_1jump_4b_millions: 325, blackfrog_1jump_10b_millions: 450,
                blackfrog_2jump_1b_millions: 375, blackfrog_2jump_4b_millions: 450, blackfrog_2jump_10b_millions: 575,
                blackfrog_max_m3: 340_000,
            },
        })
    })

    it('reads only a section\'s boxes', () => {
        expect(read_freight_pricing_settings(form({ express_fee_millions: '150M', express_expiration_days: '1', express_days_to_complete: '1', corporation_free_collateral: '5b', corporation_collateral_modifier: '0.5' }), 'addons')).toEqual({
            patch: {
                express_fee_millions: 150, express_expiration_days: 1, express_days_to_complete: 1,
                corporation_free_collateral: 5_000_000_000, corporation_collateral_modifier: 0.005,
            },
        })
        const read = read_freight_pricing_settings(form({ ...valid, show_savings: 'on' }), 'collateral')
        expect('patch' in read && read.patch.show_savings).toBe(true)
        expect('patch' in read && 'jfc_level' in read.patch).toBe(false)
    })

    it('reads fee boxes as ISK or as millions', () => {
        expect(parse_millions('8M')).toBe(8)
        expect(parse_millions('1.5B')).toBe(1500)
        expect(parse_millions('7.5')).toBe(7.5)
        expect(parse_millions('150,000,000')).toBe(150)
        expect(parse_millions('350,000')).toBe(0.35)
        expect(parse_millions('lots')).toBeNaN()
    })

    it('names the first bad box', () => {
        expect(read_freight_pricing_settings(form({ ...valid, jdc_level: '6' }))).toEqual({ invalid: 'jdc_level' })
        expect(read_freight_pricing_settings(form({ ...valid, cyno_fee_millions: 'lots' }))).toEqual({ invalid: 'cyno_fee_millions' })
        expect(read_freight_pricing_settings(form({ ...valid, standard_max_collateral: 'many' }))).toEqual({ invalid: 'standard_max_collateral' })
        expect(read_freight_pricing_settings(form({ ...valid, express_expiration_days: '0' }))).toEqual({ invalid: 'express_expiration_days' })
    })
})

describe('freight_system_names', () => {
    it('splits pasted names on lines and commas', () => {
        expect(freight_system_names('Amamake\nHuola, Assah\n\n  Auga ')).toEqual(['Amamake', 'Huola', 'Assah', 'Auga'])
    })
})

describe('buyback_summaries', () => {
    const t = i18n(new URL('https://my.minmatar.org/market/buyback/settings/')).t
    const station = (short_name: string, main: boolean) => ({ location_id: 1, name: short_name, short_name, main })
    const settings = (overrides: Partial<BuybackEditorSettings>) =>
        ({ active: true, items: [], stations: [], coordinators: [], ...overrides }) as unknown as BuybackEditorSettings

    it('says the main station and how many more', () => {
        const summary = (...stations: ReturnType<typeof station>[]) => buyback_summaries(settings({ stations }), t).stations
        expect(summary()).toBe('Not set')
        expect(summary(station('Amo', true))).toBe('Amo')
        expect(summary(station('Amo', true), station('Auner', false), station('Gukarla', false))).toBe('Amo + 2')
    })

    it('counts coordinators', () => {
        const coordinators = [{ user_id: 1, character_id: null, name: 'Tovi Karsk' }]
        expect(buyback_summaries(settings({ coordinators }), t).coordinators).toBe('1')
    })
})

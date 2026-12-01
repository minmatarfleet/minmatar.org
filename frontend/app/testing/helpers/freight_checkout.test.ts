import { describe, expect, it } from 'vitest'

import {
    capped_freight_quote,
    freight_error_field,
    freight_lane_has_standard_route,
    freight_quote_choices,
    freight_savings,
    freight_standard_route_groups,
    freight_station_options,
    freight_system_groups,
    freight_volume_locked,
} from '@helpers/fetching/freights'
import {
    amamake_destinations,
    core_freight_quote,
    corporation_freight_quote,
    freeform_freight_quote,
    freight_systems,
    no_savings_freight_quote,
    standard_routes,
} from '../../rust/fixtures/features/freight'

describe('freight_station_options', () => {
    it('lists open places, then two kickout stations, and counts the rest', () => {
        const options = freight_station_options(amamake_destinations)
        expect(options.open.map((place) => place.name)).toEqual([
            'Amamake - Keepstar',
            'Amamake III - Paragon Fulfillment Center',
            'Amamake II - Expert Distribution Warehouse',
            'Amamake - Rattini Tribe Freeport',
        ])
        expect(options.kickout.map((place) => place.name)).toEqual([
            'Amamake II - Brutor Tribe Bureau',
            'Amamake VI - Moon 10 - Republic Fleet Logistic Support',
        ])
        expect(options.kickout_more).toBe(9)
    })

    it('is empty without destinations', () => {
        expect(freight_station_options(null)).toEqual({ open: [], shown: [], more: [], kickout: [], kickout_more: 0 })
    })

    it('lists five open places, then the rest behind a more button, keeping the picked one', () => {
        const busy = {
            ...amamake_destinations,
            destinations: Array.from({ length: 9 }, (_, index) => ({ ...amamake_destinations.destinations[0], location_id: index + 1, name: `Place ${index + 1}` })),
        }
        const options = freight_station_options(busy, 8)
        expect(options.shown.map((place) => place.location_id)).toEqual([1, 2, 3, 4, 5, 8])
        expect(options.more.map((place) => place.location_id)).toEqual([6, 7, 9])
    })

    it('lists six open places in full', () => {
        const six = { ...amamake_destinations, destinations: amamake_destinations.destinations.slice(0, 6).map((place) => ({ ...place, blocked: false })) }
        expect(freight_station_options(six).more).toEqual([])
    })
})

describe('freight_volume_locked', () => {
    it('locks a freeform lane to the full load', () => {
        expect(freight_volume_locked(freeform_freight_quote, [])).toBe(true)
        expect(freight_volume_locked(corporation_freight_quote, [])).toBe(true)
    })

    it('leaves a standard route free', () => {
        expect(freight_volume_locked(core_freight_quote, standard_routes)).toBe(false)
    })

    it('leaves a lane with a standard route free when freeform priced this load', () => {
        const lane = standard_routes.find((route) => route.route_id === 14)!
        const quote = { ...freeform_freight_quote, origin: lane.origin, destination: lane.destination }
        expect(freight_lane_has_standard_route(standard_routes, lane.origin.location_id, lane.destination.location_id)).toBe(true)
        expect(freight_volume_locked(quote, standard_routes)).toBe(false)
    })

    it('is free with no quote', () => {
        expect(freight_volume_locked(null, [])).toBe(false)
    })
})

describe('freight_error_field', () => {
    it('shows each error at the field that caused it', () => {
        expect(freight_error_field('collateral_over_cap')).toBe('collateral')
        expect(freight_error_field('too_large')).toBe('m3')
        expect(freight_error_field('same_system')).toBe('to')
        expect(freight_error_field('urgent_not_allowed')).toBe('addons')
        expect(freight_error_field('system_not_served')).toBe('route')
        expect(freight_error_field('something_new')).toBe('route')
    })
})

describe('freight_savings', () => {
    it('shows PushX and Black Frog when they are dearer', () => {
        expect(freight_savings(freeform_freight_quote)).toEqual([
            { key: 'pushx', amount: 258_600_000, pct: 65 },
            { key: 'blackfrog', amount: 308_600_000, pct: 69 },
        ])
    })

    it('hides them when the settings do, or the estimate is missing or cheaper', () => {
        expect(freight_savings(no_savings_freight_quote)).toEqual([])
        expect(freight_savings({ ...freeform_freight_quote, blackfrog_estimate: null, pushx_estimate: 100_000_000 })).toEqual([])
    })
})

describe('freight_standard_route_groups', () => {
    it('groups "From" the From system, then "Into" the To system', () => {
        const groups = freight_standard_route_groups(standard_routes)
        expect(groups.map((group) => [group.group, group.system_name, group.routes.length])).toEqual([
            ['from', 'Jita', 3],
            ['into', 'Huola', 2],
        ])
    })
})

describe('freight_system_groups', () => {
    it('lists trade hubs, then regions by size, then single-system regions', () => {
        const groups = freight_system_groups(freight_systems)
        expect(groups.map((group) => [group.kind, group.name, group.systems.map((system) => system.name)])).toEqual([
            ['hubs', '', ['Hek', 'Jita']],
            ['region', 'Metropolis', ['Auner', 'Gukarla', 'Resbroko']],
            ['region', 'Heimatar', ['Amamake', 'Auga']],
            ['region', 'The Bleak Lands', ['Huola', 'Kourmonen']],
            ['other', '', ['Assah']],
        ])
    })
})

describe('freight_quote_choices', () => {
    it('reads Alliance logistics, Express and Urgent from the form', () => {
        const form: Record<string, string> = { corporation_id: '98000001', express: 'true' }
        expect(freight_quote_choices((name) => form[name])).toEqual({ corporation_id: 98000001, express: true, urgent: false })
        expect(freight_quote_choices(() => undefined)).toEqual({ corporation_id: null, express: false, urgent: false })
    })
})

describe('capped_freight_quote', () => {
    const too_large = { error: { code: 'too_large', detail: 'That\'s more than one jump freighter load.' } }
    const quote_with = (max_m3: number | null) => ({ quote: { ...freeform_freight_quote, max_m3 } })

    it('quotes the lane maximum when the volume is over one load', async () => {
        const asked: number[] = []
        const capped = await capped_freight_quote(too_large, 400_000, async (m3) => {
            asked.push(m3)
            return quote_with(350_000)
        })
        expect(asked).toEqual([0, 350_000])
        expect(capped.capped_m3).toBe(350_000)
        expect(capped.result.quote).toBeTruthy()
    })

    it('leaves other results alone', async () => {
        const result = quote_with(350_000)
        const quote_at = async () => { throw new Error('not asked') }
        expect(await capped_freight_quote(result, 1_000, quote_at)).toEqual({ result, capped_m3: null })
        expect(await capped_freight_quote(too_large, null, quote_at)).toEqual({ result: too_large, capped_m3: null })
    })

    it('keeps the error when the maximum is unknown or the lookup fails', async () => {
        expect(await capped_freight_quote(too_large, 400_000, async () => quote_with(null))).toEqual({ result: too_large, capped_m3: null })
        expect(await capped_freight_quote(too_large, 400_000, async () => quote_with(500_000))).toEqual({ result: too_large, capped_m3: null })
        expect(await capped_freight_quote(too_large, 400_000, async (m3) => m3 === 0 ? quote_with(350_000) : too_large)).toEqual({ result: too_large, capped_m3: null })
        expect(await capped_freight_quote(too_large, 400_000, async () => { throw new Error('API down') })).toEqual({ result: too_large, capped_m3: null })
    })
})

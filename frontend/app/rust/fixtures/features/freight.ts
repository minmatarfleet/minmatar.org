// Fixtures for the Freight checkout stories (rust/stories/features/freight/).
// Typed with the API types so `npm run check` fails when the API or the props change.
import type {
    FreightDestinations,
    FreightPreset,
    FreightQuote,
    FreightQuoteError,
    FreightQuotePlace,
    FreightStandardRoute,
    FreightSystem,
} from '@dtypes/api.minmatar.org'

// ---------------------------------------------------------------------------
// Places
// ---------------------------------------------------------------------------
const jita: FreightQuotePlace = { location_id: 60003760, name: 'Jita IV - Moon 4 - Caldari Navy Assembly Plant', solar_system_id: 30000142, solar_system_name: 'Jita' }
const huola: FreightQuotePlace = { location_id: 1043447911311, name: 'Huola - Bombeldo\'s Freeport Factory', solar_system_id: 30003067, solar_system_name: 'Huola' }
const amamake: FreightQuotePlace = { location_id: 1022167642188, name: 'Amamake - Keepstar', solar_system_id: 30002537, solar_system_name: 'Amamake' }
const assah: FreightQuotePlace = { location_id: 60015176, name: 'Assah VI - Paragon Fulfillment Center', solar_system_id: 30000075, solar_system_name: 'Assah' }
const auner: FreightQuotePlace = { location_id: 1046664001931, name: 'Auner - Guru Forge', solar_system_id: 30002091, solar_system_name: 'Auner' }

// ---------------------------------------------------------------------------
// Quotes (FreightQuoteResult, FreightContractInstructions)
// ---------------------------------------------------------------------------
/** A public pilot, Jita → Huola: freeform, a full load, savings shown. */
export const freeform_freight_quote: FreightQuote = {
    kind: 'freeform',
    service: 'standard',
    corporation: null,
    express: false,
    urgent: false,
    contract_title: '',
    discount: null,
    route_id: null,
    origin: jita,
    destination: huola,
    m3: 0,
    collateral: 3_500_000_000,
    reward: 141_400_000,
    isk_per_m3: 404,
    total_ly: 17,
    return_ly: 8.6,
    fuel_per_ly: 3600,
    isotope_price: 720,
    cynos: 2,
    highsec_gates: 0,
    path: [
        { from_system_id: 30000142, from_system_name: 'Jita', to_system_id: 30002091, to_system_name: 'Auner', security: 0.4, ly: 8.4 },
        { from_system_id: 30002091, from_system_name: 'Auner', to_system_id: 30003067, to_system_name: 'Huola', security: 0.4, ly: 8.6 },
    ],
    breakdown: {
        fuel_out: 44_100_000,
        fuel_back: 22_300_000,
        cynos: 15_000_000,
        highsec: 0,
        hauler_pay: 25_000_000,
        volume_cost: 106_400_000,
        min_fee: 0,
        collateral: 35_000_000,
        express: 0,
    },
    pushx_estimate: 400_000_000,
    blackfrog_estimate: 450_000_000,
    show_savings: true,
    savings_pct: 64.7,
    max_m3: 350_000,
    max_collateral: 10_000_000_000,
    expiration_days: 3,
    days_to_complete: 3,
}
/** A standard route, Jita → Amamake: 20,000 m³ at 450 ISK/m³, fuel and cynos included. */
export const core_freight_quote: FreightQuote = {
    ...freeform_freight_quote,
    kind: 'core',
    route_id: 12,
    destination: amamake,
    m3: 20_000,
    collateral: 1_000_000_000,
    reward: 24_000_000,
    isk_per_m3: 450,
    total_ly: 12.7,
    return_ly: 0,
    path: [
        { from_system_id: 30000142, from_system_name: 'Jita', to_system_id: 30002056, to_system_name: 'Resbroko', security: 0.4, ly: 8.4 },
        { from_system_id: 30002056, from_system_name: 'Resbroko', to_system_id: 30002537, to_system_name: 'Amamake', security: 0.4, ly: 4.3 },
    ],
    breakdown: { fuel_out: 0, fuel_back: 0, cynos: 0, highsec: 0, hauler_pay: 0, volume_cost: 9_000_000, min_fee: 0, collateral: 15_000_000, express: 0 },
    pushx_estimate: 400_000_000,
    blackfrog_estimate: 375_000_000,
    savings_pct: 94,
}
/** The same lane at 40,000 m³: 450 ISK/m³ is 18M, under the 60M minimum, so the minimum is the price. */
export const core_freight_quote_minimum: FreightQuote = {
    ...core_freight_quote,
    m3: 40_000,
    reward: 75_000_000,
    breakdown: { ...core_freight_quote.breakdown, volume_cost: 60_000_000, min_fee: 60_000_000 },
    savings_pct: 81.3,
}
const rattini_corporation = { corporation_id: 98000001, name: 'Rattini Tribe', ticker: 'RAT' }
/** Alliance logistics, Huola → Assah: the trip at cost, collateral free. */
export const corporation_freight_quote: FreightQuote = {
    ...freeform_freight_quote,
    service: 'corporation',
    corporation: rattini_corporation,
    origin: huola,
    destination: assah,
    collateral: 3_000_000_000,
    reward: 49_400_000,
    isk_per_m3: 142,
    total_ly: 8.1,
    return_ly: 8.1,
    cynos: 1,
    path: [
        { from_system_id: 30003067, from_system_name: 'Huola', to_system_id: 30000075, to_system_name: 'Assah', security: 0.3, ly: 8.1 },
    ],
    breakdown: { fuel_out: 20_950_000, fuel_back: 20_950_000, cynos: 7_500_000, highsec: 0, hauler_pay: 0, volume_cost: 49_400_000, min_fee: 0, collateral: 0, express: 0 },
    pushx_estimate: 400_000_000,
    blackfrog_estimate: 325_000_000,
    savings_pct: 87.7,
    max_collateral: null,
}
/** Alliance logistics an FC marked Urgent and Express: the fee, short windows, the description. */
export const urgent_express_freight_quote: FreightQuote = {
    ...corporation_freight_quote,
    express: true,
    urgent: true,
    contract_title: 'URGENT EXPRESS',
    reward: 199_400_000,
    breakdown: { ...corporation_freight_quote.breakdown, express: 150_000_000 },
    savings_pct: 50.2,
    expiration_days: 1,
    days_to_complete: 1,
}
/** The settings hide the savings rows. */
export const no_savings_freight_quote: FreightQuote = {
    ...freeform_freight_quote,
    show_savings: false,
}
export const collateral_over_cap_freight_error: FreightQuoteError = {
    code: 'collateral_over_cap',
    detail: 'Collateral is over the limit for this route.',
}
export const blocked_station_freight_error: FreightQuoteError = {
    code: 'station_blocked',
    detail: 'Jump freighters can\'t dock at Amamake VI - Brutor Tribe Treasury (Minmatar Station: Kickout, horizontal).',
}

// ---------------------------------------------------------------------------
// Station picker (FreightStationPicker)
// ---------------------------------------------------------------------------
const station = (location_id: number, name: string, station_type_id: number | null, blocked = false) => ({
    location_id,
    name,
    is_structure: station_type_id === null || station_type_id > 30000,
    station_type_id,
    station_type_name: station_type_id ? 'Station' : '',
    blocked,
    blocked_reason: blocked ? 'Minmatar Station: Kickout, horizontal' : null,
})
/** Amamake: four places to dock, then 11 kickout stations. */
export const amamake_destinations: FreightDestinations = {
    solar_system_id: 30002537,
    served: true,
    destinations: [
        station(1022167642188, 'Amamake - Keepstar', 35834),
        station(1043000000001, 'Amamake III - Paragon Fulfillment Center', 71361),
        station(60005197, 'Amamake II - Expert Distribution Warehouse', 1531),
        station(1043000000002, 'Amamake - Rattini Tribe Freeport', null),
        station(60015026, 'Amamake II - Brutor Tribe Bureau', 2502, true),
        station(60005203, 'Amamake VI - Moon 10 - Republic Fleet Logistic Support', 2501, true),
        ...Array.from({ length: 9 }, (_, index) => station(60005300 + index, `Amamake ${index + 1} - Kickout Station`, 2501, true)),
    ],
}
/** Jita: nine places to dock, busiest first, then one kickout station. */
export const jita_destinations: FreightDestinations = {
    solar_system_id: 30000142,
    served: true,
    destinations: [
        station(60003760, 'Jita IV - Moon 4 - Caldari Navy Assembly Plant', 52678),
        station(60003466, 'Jita IV - Moon 4 - Caldari Business Tribunal Bureau Offices', 1529),
        station(60002242, 'Jita IV - Caldari Business Tribunal Information Center', 1529),
        station(60000361, 'Jita IV - Moon 10 - Caldari Constructions Production Plant', 1529),
        station(60000364, 'Jita IV - Moon 11 - Expert Housing Production Plant', 1529),
        station(60000451, 'Jita IV - Moon 5 - Caldari Navy Assembly Plant', 1529),
        station(60002959, 'Jita VI - Hyasyoda Corporation Refinery', 1529),
        station(60015169, 'Jita VI - Paragon Fulfillment Center', 1529),
        station(60004423, 'Jita VIII - Quafe Company Trade Embassy', 1529),
        station(60012667, 'Jita II - Sebiestor Tribe Trade Embassy', 2501, true),
    ],
}
/** A system outside the bank. */
export const not_served_destinations: FreightDestinations = {
    solar_system_id: 30002545,
    served: false,
    destinations: [],
}

// ---------------------------------------------------------------------------
// Standard routes (FreightStandardRoutes)
// ---------------------------------------------------------------------------
const standard_route = (route_id: number, origin: FreightQuotePlace, destination: FreightQuotePlace, isk_per_m3: number, group: 'from' | 'into'): FreightStandardRoute =>
    ({ route_id, origin, destination, isk_per_m3, group })
/** From Jita, and into Huola. */
export const standard_routes: FreightStandardRoute[] = [
    standard_route(12, jita, amamake, 400, 'from'),
    standard_route(13, jita, auner, 400, 'from'),
    standard_route(14, jita, huola, 450, 'from'),
    standard_route(15, amamake, huola, 150, 'into'),
    standard_route(16, assah, huola, 160, 'into'),
]

// ---------------------------------------------------------------------------
// Preset stations (FreightPresets)
// ---------------------------------------------------------------------------
const preset = (place: FreightQuotePlace, short_name: string): FreightPreset => ({ ...place, short_name })
/** The standard routes' ends, busiest first. */
export const freight_presets: FreightPreset[] = [
    preset(amamake, 'Amamake Keepstar'),
    preset(jita, 'Jita 4-4'),
    preset(huola, 'Huola Freeport'),
    preset(auner, 'Auner Guru Forge'),
]

// ---------------------------------------------------------------------------
// Supported systems (FreightSupportedSystems)
// ---------------------------------------------------------------------------
const system = (solar_system_id: number, name: string, region_name: string, security: number, is_hub = false): FreightSystem =>
    ({ solar_system_id, name, region_name, security, is_hub, is_highsec: security >= 0.45 })
export const freight_systems: FreightSystem[] = [
    system(30000142, 'Jita', 'The Forge', 0.9, true),
    system(30002053, 'Hek', 'Metropolis', 0.8, true),
    system(30002091, 'Auner', 'Metropolis', 0.4),
    system(30002056, 'Resbroko', 'Metropolis', 0.4),
    system(30002102, 'Gukarla', 'Metropolis', 0.1),
    system(30002537, 'Amamake', 'Heimatar', 0.4),
    system(30002542, 'Auga', 'Heimatar', 0.4),
    system(30003067, 'Huola', 'The Bleak Lands', 0.4),
    system(30003068, 'Kourmonen', 'The Bleak Lands', 0.4),
    system(30000075, 'Assah', 'Derelik', 0.3),
]

/** WINTER20 on the standard route: 20% off the whole reward. */
export const discounted_freight_quote: FreightQuote = {
    ...core_freight_quote,
    reward: 19_200_000,
    contract_title: 'WINTER20',
    discount: { code: 'WINTER20', error: '', percent: 20, amount: 4_800_000, last_day: '2026-12-31' },
}

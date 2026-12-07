// Fixtures for the Freight settings stories (rust/stories/features/freight/FreightRoute*, FreightPricingPreview,
// FreightSavingsPreview). Typed with the API types so `npm run check` fails when the API or the props change.
import type {
    FreightManageRoute,
    FreightPricingPreview,
    FreightPricingSettings,
    FreightQuote,
    FreightRouteLocation,
} from '@dtypes/api.minmatar.org'
import { freight_lanes, freight_preview_lanes } from '@helpers/market_settings'

// ---------------------------------------------------------------------------
// Stations
// ---------------------------------------------------------------------------
const jita: FreightRouteLocation = { location_id: 60003760, name: 'Jita IV - Moon 4 - Caldari Navy Assembly Plant', short_name: 'Jita', solar_system_id: 30000142, solar_system_name: 'Jita', security: 0.95 }
const amamake: FreightRouteLocation = { location_id: 1022167642188, name: 'Amamake - Keepstar', short_name: 'Amamake', solar_system_id: 30002537, solar_system_name: 'Amamake', security: 0.4 }
const huola: FreightRouteLocation = { location_id: 1043447911311, name: 'Huola - Bombeldo\'s Freeport Factory', short_name: 'Huola · Bombeldo\'s Factory', solar_system_id: 30003067, solar_system_name: 'Huola', security: 0.4 }
const assah: FreightRouteLocation = { location_id: 60015176, name: 'Assah VI - Paragon Fulfillment Center', short_name: 'Assah', solar_system_id: 30000075, solar_system_name: 'Assah', security: 0.3 }
const odebeinn: FreightRouteLocation = { location_id: 1045889402221, name: 'Odebeinn - Rattini Fortizar', short_name: 'Odebeinn', solar_system_id: 30002538, solar_system_name: 'Odebeinn', security: 0.3 }
const evati: FreightRouteLocation = { location_id: 1046002311442, name: 'Evati - Tribal Astrahus', short_name: 'Evati', solar_system_id: 30002539, solar_system_name: 'Evati', security: 0.2 }

// ---------------------------------------------------------------------------
// Routes (FreightRouteLanes, FreightRouteEditor)
// ---------------------------------------------------------------------------
const route = (route_id: number, origin: FreightRouteLocation, destination: FreightRouteLocation, over: Partial<FreightManageRoute> = {}): FreightManageRoute => ({
    route_id,
    origin,
    destination,
    route_type: 'rate',
    isk_per_m3: 400,
    alliance_isk_per_m3: 250,
    collateral_modifier: 0.01,
    fixed_fee_millions: 0,
    xl_fee_millions: 0,
    max_m3: null,
    max_collateral: null,
    min_fee_millions: 25,
    expiration_days: 7,
    days_to_complete: 3,
    active: true,
    shadow_contracts: false,
    is_core: true,
    fee_never_applies: false,
    freeform_full_load: 150_000_000,
    quote: { m3: 200_000, collateral: 2_000_000_000, cost: 100_000_000, fee_never_applies: false },
    ...over,
})

/** Jita ⇄ Amamake, the same both ways. */
export const jita_amamake_route = route(12, jita, amamake)
export const amamake_jita_route = route(13, amamake, jita)
/** Jita ⇄ Huola at 450 ISK/m³: a freeform full load is cheaper above ~236,000 m³. */
export const jita_huola_route = route(14, jita, huola, { isk_per_m3: 450, alliance_isk_per_m3: 300, expiration_days: 3, freeform_full_load: 104_400_000, quote: { m3: 200_000, collateral: 2_000_000_000, cost: 110_000_000, fee_never_applies: false } })
export const huola_jita_route = route(15, huola, jita, { isk_per_m3: 450, alliance_isk_per_m3: 300, expiration_days: 3, freeform_full_load: 104_400_000 })
/** Huola ⇄ Assah, shadow contracts, priced differently each way. */
export const huola_assah_route = route(16, huola, assah, { isk_per_m3: 160, alliance_isk_per_m3: null, shadow_contracts: true, freeform_full_load: 90_000_000 })
export const assah_huola_route = route(17, assah, huola, { isk_per_m3: 180, alliance_isk_per_m3: null, shadow_contracts: true, freeform_full_load: 90_000_000 })
/** Odebeinn → Amamake, one way, no alliance price. */
export const odebeinn_amamake_route = route(18, odebeinn, amamake, { isk_per_m3: 900, alliance_isk_per_m3: null, collateral_modifier: 0.005, freeform_full_load: null })
/** Amamake → Evati: a flat fee, switched off. */
export const amamake_evati_route = route(19, amamake, evati, { route_type: 'fixed', isk_per_m3: 0, alliance_isk_per_m3: null, fixed_fee_millions: 40, active: false, freeform_full_load: null })

export const freight_settings_routes: FreightManageRoute[] = [
    jita_amamake_route,
    amamake_jita_route,
    jita_huola_route,
    huola_jita_route,
    huola_assah_route,
    assah_huola_route,
    odebeinn_amamake_route,
    amamake_evati_route,
]

// ---------------------------------------------------------------------------
// Pricing settings
// ---------------------------------------------------------------------------
export const freight_pricing_settings: FreightPricingSettings = {
    jfc_level: 4,
    jf_level: 4,
    jdc_level: 5,
    jump_range_ly: 10,
    base_fuel_per_ly: 10_000,
    fuel_per_ly: 3_600,
    isotope_price: 720,
    capacity_m3: 350_000,
    charge_return_leg: true,
    cyno_fee_millions: 8,
    highsec_gate_fee_millions: 10,
    hauler_pay_millions: 25,
    corporation_free_collateral: 5_000_000_000,
    corporation_collateral_modifier: 0.005,
    standard_collateral_modifier: 0.01,
    highsec_collateral_modifier: 0.01,
    standard_max_collateral: 10_000_000_000,
    express_fee_millions: 150,
    express_expiration_days: 1,
    express_days_to_complete: 1,
    pushx_base_millions: 200,
    pushx_per_system_millions: 100,
    pushx_express_millions: 200,
    blackfrog_express_millions: 0,
    show_savings: true,
    blackfrog_1jump_1b_millions: 250,
    blackfrog_1jump_4b_millions: 325,
    blackfrog_1jump_10b_millions: 450,
    blackfrog_2jump_1b_millions: 375,
    blackfrog_2jump_4b_millions: 450,
    blackfrog_2jump_10b_millions: 575,
    blackfrog_max_m3: 340_000,
    updated_at: null,
    updated_by: null,
}

export const freight_settings_lanes = freight_lanes(freight_settings_routes, freight_pricing_settings.capacity_m3)
export const freight_settings_preview_lanes = freight_preview_lanes(freight_settings_routes)

// ---------------------------------------------------------------------------
// Previews (FreightPricingPreview, FreightSavingsPreview)
// ---------------------------------------------------------------------------
/** Jita → Huola, 3.5B collateral, at the settings above. */
export const freight_pricing_preview: FreightPricingPreview = {
    origin_system_id: 30000142,
    origin_system_name: 'Jita',
    destination_system_id: 30003067,
    destination_system_name: 'Huola',
    collateral: 3_500_000_000,
    fuel: 66_400_000,
    fuel_out: 44_100_000,
    fuel_back: 22_300_000,
    out_ly: 17,
    return_ly: 8.6,
    midpoints: 16_000_000,
    cynos: 2,
    highsec: 0,
    legs: [
        { from_system_name: 'Jita', to_system_name: 'Auner', ly: 8.4 },
        { from_system_name: 'Auner', to_system_name: 'Huola', ly: 8.6 },
    ],
    cargo: 25_000_000,
    collateral_fee: 35_000_000,
    reward: 142_400_000,
}

/** A full load Jita → Huola at 3.5B: PushX and Black Frog both charge more. */
export const freight_savings_quote: FreightQuote = {
    kind: 'freeform',
    service: 'standard',
    corporation: null,
    express: false,
    urgent: false,
    contract_title: '',
    discount: null,
    route_id: null,
    origin: { location_id: jita.location_id, name: jita.name, solar_system_id: 30000142, solar_system_name: 'Jita' },
    destination: { location_id: huola.location_id, name: huola.name, solar_system_id: 30003067, solar_system_name: 'Huola' },
    m3: 350_000,
    collateral: 3_500_000_000,
    reward: 141_400_000,
    isk_per_m3: 404,
    total_ly: 17,
    return_ly: 8.6,
    fuel_per_ly: 3600,
    isotope_price: 720,
    cynos: 2,
    highsec_gates: 0,
    path: [],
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

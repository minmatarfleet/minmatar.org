/**
 * Helpers for the market settings screens: LP desk settings, freight routes
 * and buyback settings (pages/partials/{loyalty,freight_routes,buyback}_settings_component).
 */
import type { i18n } from '@helpers/i18n'
import { normalise_isk_text } from '@helpers/isk_shorthand'
import type {
    BuybackManageItem,
    BuybackManageSettings,
    FreightManageRoute,
    FreightRouteLocation,
    FreightRouteQuote,
    LoyaltySettingsCurrency,
} from '@dtypes/api.minmatar.org'

// Fields the backend added for these screens. They are in the generated schema;
// the intersections keep them optional so an older backend still renders.
export type LoyaltyPriceChange = {
    tier: string
    account_name: string | null
    old_isk_per_lp: number | null
    new_isk_per_lp: number | null
    changed_at: string
    changed_by: string | null
}

export type LoyaltyDeskCorp = LoyaltySettingsCurrency & {
    active_account_count?: number
    last_change?: LoyaltyPriceChange | null
}

/** What a recorded change was to, when it wasn't to one account's offer. */
export const loyalty_change_tier = (tier: string): 'standard' | 'express' | 'conversion_fee' =>
    tier === 'express' || tier === 'conversion_fee' ? tier : 'standard'

export type { FreightRouteQuote }

export type BuybackEditorItem = BuybackManageItem & {
    category_label?: string
    demand_status?: string
    demand_label?: string
    pays_rate?: number | null
}

export type BuybackEditorSettings = Omit<BuybackManageSettings, 'items'> & {
    location_name?: string | null
    items: BuybackEditorItem[]
}

const ISK_SUFFIXES: Record<string, number> = {
    '': 1,
    k: 1e3,
    m: 1e6,
    b: 1e9,
    t: 1e12,
}

/**
 * Read an ISK amount as typed: "95m", "5b", "1.5B", "1,5b", "350,000", "95 000 000",
 * "40M ISK". Returns null for an empty box and NaN for text that is not an
 * amount. The result is whole ISK.
 */
export function parse_isk(text: string | null | undefined): number | null {
    const cleaned = normalise_isk_text(text)
    if (cleaned === null)
        return NaN
    if (cleaned === '')
        return null
    const match = cleaned.match(/^(\d+(?:\.\d+)?|\.\d+)([kmbt]?)$/)
    if (!match)
        return NaN
    return Math.round(parseFloat(match[1]) * ISK_SUFFIXES[match[2]])
}

/**
 * An ISK amount for an input box, in the short form a manager types back:
 * 95000000 -> "95M", 5000000000 -> "5B", 1250000 -> "1.25M". Amounts that do
 * not fit two decimals of a unit keep every digit ("1,234,567").
 */
export function isk_input_text(value: number | null | undefined): string {
    if (value == null || !Number.isFinite(value))
        return ''
    for (const [suffix, divisor] of [['T', 1e12], ['B', 1e9], ['M', 1e6]] as const) {
        if (Math.abs(value) < divisor)
            continue
        const units = value / divisor
        if (Math.abs(Math.round(units * 100) - units * 100) < 1e-6)
            return `${Number(units.toFixed(2))}${suffix}`
    }
    return Math.round(value).toLocaleString('en-US')
}

/** LP desk table: corporation, standard, express, accounts, desk open, chevron. */
export const LP_DESK_COLSPAN = 6

/** LP desk views: all, express on, and the "no accounts" attention chip. */
export type LoyaltyDeskView = 'all' | 'express' | 'no_accounts'

export function loyalty_active_accounts(corp: LoyaltyDeskCorp): number {
    return corp.active_account_count ?? corp.accounts.filter((account) => account.is_active).length
}

export function loyalty_in_view(view: string, corp: LoyaltyDeskCorp): boolean {
    if (view === 'express')
        return corp.express_isk_per_lp !== null
    if (view === 'no_accounts')
        return loyalty_active_accounts(corp) === 0
    return true
}

/** Which orders a desk takes: both, one side, or none. */
export function loyalty_orders_key(corp: { allow_buy: boolean, allow_sell: boolean }): 'both' | 'buy' | 'sell' | 'none' {
    if (corp.allow_buy && corp.allow_sell)
        return 'both'
    if (corp.allow_buy)
        return 'buy'
    if (corp.allow_sell)
        return 'sell'
    return 'none'
}

/** Above this volume a fixed route also charges its XL fee (backend STANDARD_MAX_M3). */
export const FREIGHT_STANDARD_MAX_M3 = 350_000

/**
 * Standard routes grouped into lanes: A ⇄ B when both directions exist,
 * else one way. A lane holds every route between its two ends, the
 * first-listed direction first.
 */
export interface FreightLane {
    /** The two location ids, lowest first ("60003760-1022734985679"). */
    key:            string
    from:           FreightRouteLocation | null
    to:             FreightRouteLocation | null
    routes:         FreightManageRoute[]
    two_way:        boolean
    /** Two ways with the same prices and days, so one edit can set both. */
    same:           boolean
    shadow:         boolean
    /** Freeform's full load costs less than this route above this many m³. */
    freeform_above: number | null
    /** "Freeform cheaper" or an extra fee that never applies. */
    needs_look:     boolean
}

/** Pricing and days two directions must share to be edited as one. */
const FREIGHT_LANE_FIELDS = [
    'route_type', 'isk_per_m3', 'alliance_isk_per_m3', 'collateral_modifier', 'fixed_fee_millions',
    'xl_fee_millions', 'max_m3', 'max_collateral', 'min_fee_millions', 'expiration_days', 'days_to_complete',
] as const

export function freight_routes_match(a: FreightManageRoute, b: FreightManageRoute): boolean {
    return FREIGHT_LANE_FIELDS.every((field) => (a[field] ?? null) === (b[field] ?? null))
}

/**
 * The load above which a pilot pays less for a freeform full load than for
 * this per-m³ route (rounded to 1,000 m³), or null when the route is the
 * cheaper one up to a full freighter (`capacity_m3`).
 */
export function freight_freeform_above(
    route: Pick<FreightManageRoute, 'route_type' | 'isk_per_m3' | 'freeform_full_load'>,
    capacity_m3: number,
): number | null {
    if (route.route_type === 'fixed' || !route.isk_per_m3 || route.freeform_full_load == null)
        return null
    const crossover = route.freeform_full_load / route.isk_per_m3
    if (crossover >= capacity_m3)
        return null
    return Math.round(crossover / 1000) * 1000
}

const lane_key = (route: FreightManageRoute) => {
    const ends = [route.origin?.location_id ?? 0, route.destination?.location_id ?? 0].sort((a, b) => a - b)
    return ends.join('-')
}

export function freight_lanes(routes: FreightManageRoute[], capacity_m3: number): FreightLane[] {
    const lanes = new Map<string, FreightManageRoute[]>()
    for (const route of routes) {
        const key = lane_key(route)
        lanes.set(key, [...(lanes.get(key) ?? []), route])
    }
    return [...lanes.entries()].map(([key, members]) => {
        const first = members[0]
        const forward = members.filter((route) => route.origin?.location_id === first.origin?.location_id)
        const back = members.filter((route) => route.origin?.location_id !== first.origin?.location_id)
        const ordered = [...forward, ...back]
        const two_way = forward.length > 0 && back.length > 0
        const crossovers = ordered
            .map((route) => freight_freeform_above(route, capacity_m3))
            .filter((value): value is number => value !== null)
        const freeform_above = crossovers.length > 0 ? Math.min(...crossovers) : null
        return {
            key,
            from: first.origin,
            to: first.destination,
            routes: ordered,
            two_way,
            same: two_way && ordered.length === 2 && freight_routes_match(ordered[0], ordered[1]),
            shadow: ordered.some((route) => route.shadow_contracts),
            freeform_above,
            needs_look: freeform_above !== null || ordered.some((route) => route.fee_never_applies === true),
        }
    })
}

/** Freight route views: live, switched off, all, and the "need a look" chip. */
export type FreightRouteView = 'live' | 'off' | 'all' | 'look'

export const FREIGHT_ROUTE_VIEWS: FreightRouteView[] = ['live', 'off', 'all', 'look']

function freight_lane_matches(lane: FreightLane, query: string): boolean {
    const needle = query.trim().toLowerCase()
    if (!needle)
        return true
    return [lane.from, lane.to]
        .flatMap((place) => [place?.name, place?.short_name, place?.solar_system_name])
        .some((text) => (text ?? '').toLowerCase().includes(needle))
}

/**
 * Lanes for a view and search: Live and Off keep only the routes that are
 * (or are not) live; a lane with none left drops out.
 */
export function freight_lanes_in_view(lanes: FreightLane[], view: FreightRouteView, query: string = ''): FreightLane[] {
    return lanes
        .filter((lane) => freight_lane_matches(lane, query))
        .filter((lane) => view !== 'look' || lane.needs_look)
        .map((lane) => ({
            ...lane,
            routes: lane.routes.filter((route) => view === 'live' ? route.active : view === 'off' ? !route.active : true),
        }))
        .filter((lane) => lane.routes.length > 0)
}

/** The lane holding a route, and that route. */
export function freight_find_route(lanes: FreightLane[], route_id: number) {
    for (const lane of lanes) {
        const route = lane.routes.find((candidate) => candidate.route_id === route_id)
        if (route)
            return { lane, route }
    }
    return null
}

/** A lane the settings previews can price: a standard route's two systems (and stations, for a quote). */
export interface FreightPreviewLane {
    /** "<origin system id>-<destination system id>" */
    value:                      string
    label:                      string
    origin_system_id:           number
    destination_system_id:      number
    origin_location_id:         number
    destination_location_id:    number
}

/** Jita → Huola: the haul the checkout designs (and the backend preview) use. */
export const FREIGHT_PREVIEW_DEFAULT_LANE = '30000142-30003067'

/** One preview lane per pair of systems the standard routes join, in route order. */
export function freight_preview_lanes(routes: FreightManageRoute[]): FreightPreviewLane[] {
    const lanes = new Map<string, FreightPreviewLane>()
    for (const route of routes) {
        const origin = route.origin
        const destination = route.destination
        if (!origin?.solar_system_id || !destination?.solar_system_id || origin.solar_system_id === destination.solar_system_id)
            continue
        const value = `${origin.solar_system_id}-${destination.solar_system_id}`
        if (lanes.has(value))
            continue
        lanes.set(value, {
            value,
            label: `${origin.solar_system_name || origin.short_name} → ${destination.solar_system_name || destination.short_name}`,
            origin_system_id: origin.solar_system_id,
            destination_system_id: destination.solar_system_id,
            origin_location_id: origin.location_id,
            destination_location_id: destination.location_id,
        })
    }
    return [...lanes.values()]
}

/** The asked-for lane, else Jita → Huola, else the first. */
export function freight_preview_lane(lanes: FreightPreviewLane[], value: string | null | undefined): FreightPreviewLane | null {
    return lanes.find((lane) => lane.value === value)
        ?? lanes.find((lane) => lane.value === FREIGHT_PREVIEW_DEFAULT_LANE)
        ?? lanes[0]
        ?? null
}

/** Share (0-1) to a percentage box value: 0.012 -> "1.2". */
export function share_to_percent(share: number | null | undefined): string {
    if (share == null || !Number.isFinite(share))
        return ''
    return String(Number((share * 100).toFixed(2)))
}

/** Percentage box value to a share: "1.2" -> 0.012; empty or junk -> null. */
export function percent_to_share(text: string | null | undefined): number | null {
    const value = parseFloat(String(text ?? '').replace('%', '').trim())
    return Number.isFinite(value) ? Math.round(value * 1e4) / 1e6 : null
}

/** Buyback item views: all, or one category ("ore", "p1"). */
export function buyback_in_view(view: string, item: BuybackEditorItem): boolean {
    return view === 'all' || item.category === view
}

/** Pricing boxes posted by the freight route editor, read into API values. */
export interface FreightPricingInput {
    route_type: 'rate' | 'fixed'
    isk_per_m3: number
    /** Alliance logistics price per m³; null: the standard price. */
    alliance_isk_per_m3: number | null
    collateral_modifier: number
    fixed_fee_millions: number
    xl_fee_millions: number
    max_m3: number | null
    max_collateral: number | null
    min_fee_millions: number
}

/**
 * Read the editor's pricing boxes. ISK boxes take "95m"/"5b"; the result
 * names the first box that is not an amount instead.
 */
export function read_freight_pricing(form: FormData): { pricing: FreightPricingInput } | { invalid: string } {
    const text = (name: string) => String(form.get(name) ?? '')
    const amounts: Record<string, number | null> = {}
    for (const name of ['isk_per_m3', 'alliance_isk_per_m3', 'fixed_fee', 'xl_fee', 'max_m3', 'max_collateral', 'min_fee']) {
        const value = parse_isk(text(name))
        if (Number.isNaN(value))
            return { invalid: name }
        amounts[name] = value
    }
    const percent = text('collateral_percent').trim()
    const share = percent === '' ? 0 : percent_to_share(percent)
    if (share === null)
        return { invalid: 'collateral_percent' }
    return {
        pricing: {
            route_type: text('route_type') === 'fixed' ? 'fixed' : 'rate',
            isk_per_m3: amounts.isk_per_m3 ?? 0,
            alliance_isk_per_m3: amounts.alliance_isk_per_m3,
            collateral_modifier: share,
            fixed_fee_millions: (amounts.fixed_fee ?? 0) / 1e6,
            xl_fee_millions: (amounts.xl_fee ?? 0) / 1e6,
            max_m3: amounts.max_m3,
            max_collateral: amounts.max_collateral,
            min_fee_millions: (amounts.min_fee ?? 0) / 1e6,
        },
    }
}

type Translate = ReturnType<typeof i18n>['t']

/** The buyback settings sections' header summaries. */
export function buyback_summaries(settings: BuybackEditorSettings, t: Translate) {
    const percent = (share: number) => share_to_percent(share)
    const accepting = settings.items.filter((item) => item.active).length
    return {
        open: settings.active ? t('manage.buyback.open') : t('manage.buyback.closed'),
        rates: t('manage.buyback.rates_summary')
            .replace('~DEMAND', percent(settings.demand_jita_buy))
            .replace('~SURPLUS', percent(settings.surplus_jita_buy))
            .replace('~REFINE', percent(settings.ore_refine)),
        location: settings.location_name ?? t('manage.buyback.location_unset'),
        items: t('manage.buyback.items_summary')
            .replace('~COUNT', String(settings.items.length))
            .replace('~ACCEPTING', String(accepting)),
    }
}

/** Highest pay first; items not taken last; then by name. */
export function buyback_items_by_pay(items: BuybackEditorItem[]): BuybackEditorItem[] {
    return [...items].sort((a, b) =>
        (b.pays_rate ?? -1) - (a.pays_rate ?? -1) || a.name.localeCompare(b.name))
}

/** Freight pricing boxes: skill levels, ISK fees (millions in the API), % rates, ISK amounts, days, switches. */
const FREIGHT_PRICING_LEVELS = ['jfc_level', 'jf_level', 'jdc_level'] as const
const FREIGHT_PRICING_MILLIONS = [
    'cyno_fee_millions',
    'highsec_gate_fee_millions',
    'hauler_pay_millions',
    'express_fee_millions',
    'pushx_base_millions',
    'pushx_per_system_millions',
    'pushx_express_millions',
    'blackfrog_express_millions',
    'blackfrog_1jump_1b_millions',
    'blackfrog_1jump_4b_millions',
    'blackfrog_1jump_10b_millions',
    'blackfrog_2jump_1b_millions',
    'blackfrog_2jump_4b_millions',
    'blackfrog_2jump_10b_millions',
] as const
const FREIGHT_PRICING_PERCENT = [
    'corporation_collateral_modifier',
    'standard_collateral_modifier',
    'highsec_collateral_modifier',
] as const
const FREIGHT_PRICING_AMOUNTS = ['base_fuel_per_ly', 'capacity_m3', 'corporation_free_collateral', 'blackfrog_max_m3'] as const
/** Empty means no limit. */
const FREIGHT_PRICING_CAPS = ['standard_max_collateral'] as const
/** Whole days, at least one. */
const FREIGHT_PRICING_DAYS = ['express_expiration_days', 'express_days_to_complete'] as const
/** Switches: an unchecked box posts nothing. */
const FREIGHT_PRICING_SWITCHES = ['charge_return_leg', 'show_savings'] as const

/** The boxes each settings section saves (Freeform pricing, Add-ons, Collateral & savings). */
export const FREIGHT_PRICING_SECTIONS = {
    pricing: [
        'jfc_level', 'jf_level', 'jdc_level', 'base_fuel_per_ly', 'charge_return_leg',
        'cyno_fee_millions', 'highsec_gate_fee_millions', 'hauler_pay_millions', 'capacity_m3',
    ],
    addons: [
        'express_fee_millions', 'express_expiration_days', 'express_days_to_complete',
        'corporation_free_collateral', 'corporation_collateral_modifier',
    ],
    collateral: [
        'standard_collateral_modifier', 'highsec_collateral_modifier', 'standard_max_collateral', 'show_savings',
        'pushx_base_millions', 'pushx_per_system_millions', 'pushx_express_millions', 'blackfrog_express_millions',
        'blackfrog_1jump_1b_millions', 'blackfrog_1jump_4b_millions', 'blackfrog_1jump_10b_millions',
        'blackfrog_2jump_1b_millions', 'blackfrog_2jump_4b_millions', 'blackfrog_2jump_10b_millions',
        'blackfrog_max_m3',
    ],
} as const

export type FreightPricingSection = keyof typeof FREIGHT_PRICING_SECTIONS

export type FreightPricingSettingsInput = Record<string, number | boolean | null>

/**
 * A millions box: "8M", "1.5B" or "150,000,000" are ISK; a bare small
 * number ("7.5") is already millions, as the boxes used to ask.
 */
export function parse_millions(text: string): number {
    const cleaned = text.trim()
    if (/^\d+(?:\.\d+)?$/.test(cleaned) && parseFloat(cleaned) < 1e5)
        return parseFloat(cleaned)
    const isk = parse_isk(cleaned)
    return isk === null || Number.isNaN(isk) ? NaN : isk / 1e6
}

/**
 * Read a freight settings form into a pricing patch: every box, or only a
 * section's. Levels are 0-5, fees take "8M" (or millions, "7.5"), rates are
 * percentages ("0.5"), amounts take "5b", Express windows are whole days.
 * Names the first box that is not a value instead.
 */
export function read_freight_pricing_settings(
    form: FormData,
    section?: FreightPricingSection,
): { patch: FreightPricingSettingsInput } | { invalid: string } {
    const wanted = new Set<string>(section ? FREIGHT_PRICING_SECTIONS[section] : Object.values(FREIGHT_PRICING_SECTIONS).flat())
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const patch: FreightPricingSettingsInput = {}
    const pick = <T extends string>(names: readonly T[]) => names.filter((name) => wanted.has(name))
    for (const name of pick(FREIGHT_PRICING_LEVELS)) {
        const value = parseInt(text(name))
        if (!(value >= 0 && value <= 5))
            return { invalid: name }
        patch[name] = value
    }
    for (const name of pick(FREIGHT_PRICING_MILLIONS)) {
        const value = parse_millions(text(name))
        if (!(value >= 0))
            return { invalid: name }
        patch[name] = value
    }
    for (const name of pick(FREIGHT_PRICING_PERCENT)) {
        const value = percent_to_share(text(name))
        if (value === null || value < 0 || value > 1)
            return { invalid: name }
        patch[name] = value
    }
    for (const name of pick(FREIGHT_PRICING_AMOUNTS)) {
        const value = parse_isk(text(name))
        if (value === null || Number.isNaN(value) || value < 0)
            return { invalid: name }
        patch[name] = value
    }
    for (const name of pick(FREIGHT_PRICING_CAPS)) {
        const value = parse_isk(text(name))
        if (Number.isNaN(value))
            return { invalid: name }
        patch[name] = value
    }
    for (const name of pick(FREIGHT_PRICING_DAYS)) {
        const value = Number(text(name))
        if (!(Number.isInteger(value) && value >= 1))
            return { invalid: name }
        patch[name] = value
    }
    for (const name of pick(FREIGHT_PRICING_SWITCHES))
        patch[name] = form.get(name) === 'on'
    return { patch }
}

/** Pasted system names: one per line or comma separated, blanks dropped. */
export function freight_system_names(text: string): string[] {
    return text.split(/[\n,]/).map((name) => name.trim()).filter(Boolean)
}

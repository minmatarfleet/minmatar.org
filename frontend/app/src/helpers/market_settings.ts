/**
 * Helpers for the market settings screens: LP desk settings, freight routes
 * and buyback settings (pages/partials/{loyalty,freight_routes,buyback}_settings_component).
 */
import type { i18n } from '@helpers/i18n'
import type {
    BuybackManageItem,
    BuybackManageSettings,
    FreightManageRoute,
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

export type FreightRouteQuote = {
    m3: number
    collateral: number
    cost: number
    fee_never_applies: boolean
}

export type FreightEditorRoute = FreightManageRoute & {
    fee_never_applies?: boolean
    quote?: FreightRouteQuote | null
}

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
 * Read an ISK amount as typed: "95m", "5b", "1.5B", "350,000", "95 000 000",
 * "40M ISK". Returns null for an empty box and NaN for text that is not an
 * amount. The result is whole ISK.
 */
export function parse_isk(text: string | null | undefined): number | null {
    const cleaned = String(text ?? '')
        .trim()
        .toLowerCase()
        .replace(/isk$/, '')
        .replace(/[\s,_]/g, '')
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

/** Freight routes table: route, price, limits, days, live, chevron. */
export const FREIGHT_COLSPAN = 6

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

/** Freight views: all, live, retired, and the "fee never applies" chip. */
export function freight_in_view(view: string, route: FreightEditorRoute): boolean {
    if (view === 'live')
        return route.active
    if (view === 'retired')
        return !route.active
    if (view === 'fee_never')
        return route.fee_never_applies === true
    return true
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
    collateral_modifier: number
    fixed_fee_millions: number
    xl_fee_millions: number
    max_m3: number | null
    max_collateral: number | null
    min_fee_millions: number
    /** Empty boxes send null: the public rate, or the pricing settings value. */
    alliance_isk_per_m3: number | null
    alliance_free_collateral: number | null
    alliance_collateral_modifier: number | null
}

/**
 * Read the editor's pricing boxes. ISK boxes take "95m"/"5b"; the result
 * names the first box that is not an amount instead.
 */
export function read_freight_pricing(form: FormData): { pricing: FreightPricingInput } | { invalid: string } {
    const text = (name: string) => String(form.get(name) ?? '')
    const amounts: Record<string, number | null> = {}
    for (const name of ['isk_per_m3', 'fixed_fee', 'xl_fee', 'max_m3', 'max_collateral', 'min_fee', 'alliance_isk_per_m3', 'alliance_free_collateral']) {
        const value = parse_isk(text(name))
        if (Number.isNaN(value))
            return { invalid: name }
        amounts[name] = value
    }
    const percent = text('collateral_percent').trim()
    const share = percent === '' ? 0 : percent_to_share(percent)
    if (share === null)
        return { invalid: 'collateral_percent' }
    const alliance_percent = text('alliance_collateral_percent').trim()
    const alliance_share = alliance_percent === '' ? null : percent_to_share(alliance_percent)
    if (alliance_percent !== '' && alliance_share === null)
        return { invalid: 'alliance_collateral_percent' }
    return {
        pricing: {
            route_type: text('route_type') === 'fixed' ? 'fixed' : 'rate',
            isk_per_m3: amounts.isk_per_m3 ?? 0,
            collateral_modifier: share,
            fixed_fee_millions: (amounts.fixed_fee ?? 0) / 1e6,
            xl_fee_millions: (amounts.xl_fee ?? 0) / 1e6,
            max_m3: amounts.max_m3,
            max_collateral: amounts.max_collateral,
            min_fee_millions: (amounts.min_fee ?? 0) / 1e6,
            alliance_isk_per_m3: amounts.alliance_isk_per_m3,
            alliance_free_collateral: amounts.alliance_free_collateral,
            alliance_collateral_modifier: alliance_share,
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

/** Freight pricing boxes: skill levels, M ISK fees, % rates, ISK amounts. */
const FREIGHT_PRICING_LEVELS = ['jfc_level', 'jf_level', 'jdc_level'] as const
const FREIGHT_PRICING_MILLIONS = ['cyno_fee_millions', 'highsec_gate_fee_millions', 'hauler_pay_millions', 'min_fee_millions'] as const
const FREIGHT_PRICING_PERCENT = [
    'alliance_core_collateral_modifier',
    'alliance_freeform_collateral_modifier',
    'public_collateral_modifier',
    'highsec_collateral_modifier',
    'pushx_target_discount',
] as const
const FREIGHT_PRICING_AMOUNTS = ['base_fuel_per_ly', 'capacity_m3', 'alliance_core_free_collateral'] as const
/** Empty means no limit. */
const FREIGHT_PRICING_CAPS = ['public_max_collateral', 'alliance_max_collateral'] as const

export type FreightPricingSettingsInput = Record<string, number | boolean | null>

/**
 * Read the freight Pricing form into a settings patch. Levels are 0-5, fees
 * are millions ("7.5"), rates are percentages ("0.5"), amounts take "5b".
 * Names the first box that is not a value instead.
 */
export function read_freight_pricing_settings(form: FormData): { patch: FreightPricingSettingsInput } | { invalid: string } {
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const patch: FreightPricingSettingsInput = {}
    for (const name of FREIGHT_PRICING_LEVELS) {
        const value = parseInt(text(name))
        if (!(value >= 0 && value <= 5))
            return { invalid: name }
        patch[name] = value
    }
    for (const name of FREIGHT_PRICING_MILLIONS) {
        const value = parseFloat(text(name).replace(',', '.'))
        if (!(value >= 0))
            return { invalid: name }
        patch[name] = value
    }
    for (const name of FREIGHT_PRICING_PERCENT) {
        const value = percent_to_share(text(name))
        if (value === null || value < 0 || value > 1)
            return { invalid: name }
        patch[name] = value
    }
    for (const name of FREIGHT_PRICING_AMOUNTS) {
        const value = parse_isk(text(name))
        if (value === null || Number.isNaN(value) || value < 0)
            return { invalid: name }
        patch[name] = value
    }
    for (const name of FREIGHT_PRICING_CAPS) {
        const value = parse_isk(text(name))
        if (Number.isNaN(value))
            return { invalid: name }
        patch[name] = value
    }
    patch.charge_return_leg = form.get('charge_return_leg') === 'on'
    return { patch }
}

/** Pasted system names: one per line or comma separated, blanks dropped. */
export function freight_system_names(text: string): string[] {
    return text.split(/[\n,]/).map((name) => name.trim()).filter(Boolean)
}

import type { LoyaltyCurrency, LoyaltyCurrencyPatch, LoyaltySettingsCurrency } from '@dtypes/api.minmatar.org'
import { format_number } from '@helpers/numbers'

/** In the address, it opens the prices over the page. */
export const PRICES_PARAM = 'prices'
export const PRICES_ID = 'loyalty-prices'
export const PRICES_PARTIAL = '/partials/loyalty_prices_component/'

export interface PriceStep {
    /** The order's LP from which `rate` counts, for the whole order. */
    from:   number
    rate:   number
    /** "5M+"; empty for the price of any amount. */
    label:  string
}

/** What buyers pay per LP by the order's size, smallest order first. Empty when we have no selling price. */
export function price_steps(currency: Pick<LoyaltyCurrency, 'sell_isk_per_lp' | 'volume_discounts'>): PriceStep[] {
    if (!currency.sell_isk_per_lp) return []
    return [
        { from: 0, rate: currency.sell_isk_per_lp, label: '' },
        ...[...currency.volume_discounts]
            .sort((a, b) => a.from_lp - b.from_lp)
            .map(({ from_lp, isk_per_lp }) => ({ from: from_lp, rate: isk_per_lp, label: `${format_number(from_lp, 3)}+` })),
    ]
}

/** The same rule as `selling_rate()` in backend/industry/helpers/lp_purchases.py, for an Alpine scope with `lp`. */
export const rate_getter = (steps: PriceStep[]) =>
    `get rate() { return ${JSON.stringify(steps.map(({ from, rate }) => ({ from, rate })))}.filter((step) => step.from <= this.lp).at(-1)?.rate ?? 0 }`

const digits = (value: FormDataEntryValue | null) => parseInt(String(value ?? '').replace(/\D/g, '')) || 0

/** The prices dialog as posted. */
export function parse_prices(form: FormData) {
    const rates = form.getAll('discount_isk_per_lp')
    return {
        default_isk_per_lp: digits(form.get('default_isk_per_lp')),
        sell_isk_per_lp: digits(form.get('sell_isk_per_lp')),
        volume_discounts: form.getAll('discount_from_lp').map((from_lp, i) => ({
            from_lp: digits(from_lp),
            isk_per_lp: digits(rates[i] ?? null),
        })),
        conversion_fee_percent: digits(form.get('conversion_fee_percent')),
        purchase_contract_to: String(form.get('purchase_contract_to') ?? ''),
        allow_buy: form.get('allow_buy') === 'on',
        allow_sell: form.get('allow_sell') === 'on',
    } satisfies LoyaltyCurrencyPatch
}

export type LoyaltyPrices = Pick<LoyaltySettingsCurrency, keyof ReturnType<typeof parse_prices>>

/** The page under the dialog without `prices`, so saving doesn't open it again. */
export function page_under_prices(current_url: string | null, fallback: string): string {
    try {
        const url = new URL(current_url ?? '')
        url.searchParams.delete(PRICES_PARAM)
        return url.pathname + url.search
    } catch {
        return fallback
    }
}

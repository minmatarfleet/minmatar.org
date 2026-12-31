export const number_name = (val: number, locale:string) => {
    if (val < 1000)
        return '';

    const shorten_number:string = Intl.NumberFormat(
        locale,
        {
            notation: "compact",       
            compactDisplay: "long",
            maximumFractionDigits: 1
        }
    ).format(val)
    
    return `${is_approxixmation(shorten_number, val) ? '≈ ' : ''}${shorten_number}`;
}

function is_approxixmation(shorten_number:string, val:number):boolean {
    // Multiplying by 10 to remove floating point error
    return ( (10*val)%(10*parseFloat(shorten_number.split(' ')[0])) != 0 );
}

export const number_thousand_separator = (val: number, locale:string = 'en-US') => {
    return val.toLocaleString(locale, {
        minimumFractionDigits: 0,
        maximumFractionDigits: 0,
    })
}

/**
 * Converts a number to a string with a suffix (K, M, B, T).
 * @param num The number to format
 * @param digits The number of decimal places to keep
 */ 
export function format_number(num: number, digits: number = 1): string {
    const lookup = [
        { value: 1, symbol: "" },
        { value: 1e3, symbol: "K" },
        { value: 1e6, symbol: "M" },
        { value: 1e9, symbol: "B" },
        { value: 1e12, symbol: "T" },
        { value: 1e15, symbol: "P" },
        { value: 1e18, symbol: "E" }
    ];

    const rx = /\.0+$|(\.[0-9]*[1-9])0+$/;
    const item = lookup.slice().reverse().find((item) => {
        return num >= item.value;
    });

    return item 
        ? (num / item.value).toFixed(digits).replace(rx, "$1") + item.symbol 
        : "0";
}

/**
 * One step of a compact number format: values at or above `min` are divided
 * by `divisor` and shown with `digits` decimals and `suffix`.
 */
export interface CompactTier {
    min: number
    divisor: number
    digits: number
    suffix: string
}

/** A compact number format. Below the smallest tier a number is written whole. */
export interface CompactFormat {
    /** Largest first. */
    tiers: readonly CompactTier[]
    /** Drop trailing zeros after rounding ("1.50B" -> "1.5B", "2.0M" -> "2M"). */
    trim_zeros?: boolean
    /** Sign for negative values (default '-'). */
    minus?: string
    /** Sign for positive values (default none). */
    plus?: string
}

const tier = (min: number, divisor: number, digits: number, suffix: string): CompactTier =>
    ({ min, divisor, digits, suffix })

const unit_tiers = (divisor: number, suffix: string): CompactTier[] => [
    tier(divisor * 100, divisor, 0, suffix),
    tier(divisor * 10, divisor, 1, suffix),
    tier(divisor, divisor, 2, suffix),
]

/**
 * The one way the site shortens an amount: three figures, no trailing zeros and
 * a true minus sign. 14B, 95.6B, 1.43T, 700M, 31.3K, 950.
 */
export const SHORT_AMOUNT: CompactFormat = {
    tiers: [...unit_tiers(1e12, 'T'), ...unit_tiers(1e9, 'B'), ...unit_tiers(1e6, 'M'), ...unit_tiers(1e3, 'K')],
    trim_zeros: true,
    minus: '\u2212',
}

/** SHORT_AMOUNT for a difference: +1.25B, −1.25B. */
export const SHORT_AMOUNT_SIGNED: CompactFormat = { ...SHORT_AMOUNT, plus: '+' }

/**
 * `format_compact` as a source of a browser function, for an Alpine `x-data`:
 *
 *   x-data={`{ short: ${SHORT_AMOUNT_TEXT}, ... }`}   ->   short(95_600_000_000)   ->   "95.6B"
 */
export const SHORT_AMOUNT_TEXT = `(value) => {
    const abs = Math.abs(Number(value) || 0)
    const three = (part) => Number(part.toFixed(part >= 100 ? 0 : part >= 10 ? 1 : 2))
    let index = [1e12, 1e9, 1e6, 1e3].findIndex((size) => abs >= size)
    const shown = (at) => at === -1 ? Math.round(abs) : three(abs / [1e12, 1e9, 1e6, 1e3][at])
    if (index !== 0 && shown(index) >= 1000) index = index === -1 ? 3 : index - 1
    return (value < 0 ? '\u2212' : '') + shown(index) + (index === -1 ? '' : 'TBMK'[index])
}`

/** `format_isk` as a source of a browser function: "14B ISK". */
export const SHORT_ISK_TEXT = `(value) => (${SHORT_AMOUNT_TEXT})(value) + '\u00a0ISK'`

const PLAIN_TIER: CompactTier = tier(0, 1, 0, '')

function tier_text(abs: number, step: CompactTier, trim_zeros: boolean): string {
    const text = (abs / step.divisor).toFixed(step.digits)
    return trim_zeros && text.includes('.') ? text.replace(/\.?0+$/, '') : text
}

/**
 * Format a number with a compact format. `null`, `undefined` and non-finite
 * values return `empty`. When rounding carries a value into the next unit
 * ("1000K"), it is shown in that unit instead ("1M").
 */
export function format_compact(
    value: number | null | undefined,
    format: CompactFormat = SHORT_AMOUNT,
    empty: string = '—',
): string {
    if (value == null || !Number.isFinite(value))
        return empty

    const abs = Math.abs(value)
    const sign = value < 0 ? (format.minus ?? '-') : value > 0 ? (format.plus ?? '') : ''
    const tiers = format.tiers
    const trim_zeros = format.trim_zeros ?? false

    let index = tiers.findIndex(step => abs >= step.min)
    let step = index === -1 ? PLAIN_TIER : tiers[index]
    let text = index === -1 ? String(Math.round(abs)) : tier_text(abs, step, trim_zeros)

    // Promote "1000K" to "1M": only across a unit change, never between two
    // precisions of the same unit.
    let next = index === -1 ? tiers.length - 1 : index - 1
    while (next >= 0 && tiers[next].divisor > step.divisor && Number(text) * step.divisor >= tiers[next].min) {
        index = next
        step = tiers[index]
        text = tier_text(abs, step, trim_zeros)
        next = index - 1
    }

    return `${sign}${text}${step.suffix}`
}

/**
 * ISK in a list, a card or a report: "14B ISK". Missing values show `empty`.
 * Leave the unit out (`unit: false`) only where the label, heading or sentence
 * right beside it already says ISK.
 */
export function format_isk(
    value: number | null | undefined,
    options: { unit?: boolean, empty?: string, format?: CompactFormat } = {},
): string {
    const empty = options.empty ?? '—'
    if (value == null || !Number.isFinite(value))
        return empty
    return `${format_compact(value, options.format ?? SHORT_AMOUNT, empty)}${options.unit === false ? '' : '\u00a0ISK'}`
}

/** Whole ISK with thousands separators ("1,234,568"), only where someone pays it, or in a tooltip. Null-safe. */
export function format_isk_full(
    value: number | null | undefined,
    locale: string = 'en-US',
    empty: string = '—',
): string {
    if (value == null || !Number.isFinite(value))
        return empty
    return number_thousand_separator(Math.round(value), locale)
}

export function format_volume_m3(volume: number): string {
    if (!Number.isFinite(volume))
        return '0'
    return format_number(volume)
}

export function format_hours(hours: number): string {
    if (!Number.isFinite(hours))
        return '0'
    const rounded = Math.round(hours * 10) / 10
    if (Number.isInteger(rounded))
        return String(rounded)
    return rounded.toFixed(1)
}
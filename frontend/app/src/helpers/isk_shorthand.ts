/**
 * ISK amounts typed the way pilots write them ("1.8m", "800k", "2b",
 * "1,500,000"), for number grids such as SRP amounts.
 */

const UNITS: { suffix: string, value: number }[] = [
    { suffix: 'B', value: 1_000_000_000 },
    { suffix: 'M', value: 1_000_000 },
    { suffix: 'k', value: 1_000 },
]

const MULTIPLIERS: Record<string, number> = { k: 1_000, m: 1_000_000, b: 1_000_000_000 }

/**
 * Lower-cased amount text with spaces, underscores and a trailing "isk"
 * removed, and its commas resolved: a single comma before one or two digits
 * is a decimal point ("1,5b" is 1.5b, as pilots with a decimal comma type
 * it), other commas must group thousands ("1,500,000"). Null when the commas
 * fit neither ("1,5,0").
 */
export function normalise_isk_text(text: string | null | undefined): string | null {
    const cleaned = String(text ?? '')
        .trim()
        .toLowerCase()
        .replace(/isk$/, '')
        .replace(/[\s_]/g, '')
    if (!cleaned.includes(','))
        return cleaned
    const decimal = cleaned.match(/^(\d+),(\d{1,2})([a-z]?)$/)
    if (decimal)
        return `${decimal[1]}.${decimal[2]}${decimal[3]}`
    if (/^\d{1,3}(,\d{3})+(\.\d+)?[a-z]?$/.test(cleaned))
        return cleaned.replace(/,/g, '')
    return null
}

/**
 * Whole ISK from "1.8m", "1,8m", "800k", "2B", "1,500,000" or "1 500 000 ISK".
 * Null when the text is not an amount (empty, negative, letters).
 */
export function parse_isk_shorthand(text: string | null | undefined): number | null {
    const cleaned = normalise_isk_text(text)
    if (cleaned === null)
        return null
    const match = cleaned.match(/^(\d+(?:\.\d+)?|\.\d+)([kmb])?$/)
    if (!match)
        return null
    const amount = Number(match[1]) * (match[2] ? MULTIPLIERS[match[2]] : 1)
    return Number.isFinite(amount) ? Math.round(amount) : null
}

/**
 * The shortest exact shorthand ("1.8M", "800k", "1,234,567"): it parses back
 * to the same number, so an untouched field never reads as a change.
 */
export function format_isk_shorthand(value: number, locale: string = 'en-US'): string {
    for (const unit of UNITS) {
        if (value < unit.value)
            continue
        const scaled = value / unit.value
        // "12345.678k" is exact but unreadable: a smaller unit must stay under 1000.
        if (scaled >= 1000 && unit !== UNITS[0])
            continue
        // Up to three decimals, and only when exact.
        if (Math.round(scaled * 1000) === scaled * 1000)
            return `${Number(scaled.toFixed(3))}${unit.suffix}`
    }
    return Math.round(value).toLocaleString(locale)
}

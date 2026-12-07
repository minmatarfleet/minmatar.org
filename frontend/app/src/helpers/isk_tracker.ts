/**
 * Number formatting and the 90-day range scale for the reactions tracker
 * (partials/reactions_tracker_component), ported from the approved design.
 */

/** ISK in millions: `236M`, `1.7M`, `−3.2M`, `0`. `digits` 0 rounds to whole millions. */
export function format_millions(value: number, digits: number = 1): string {
    const millions = value / 1e6
    const abs = Math.abs(millions)
    if (abs < 0.05)
        return '0'
    const text = abs >= 100 || digits === 0
        ? abs.toFixed(0)
        : abs.toFixed(digits).replace(/\.?0+$/, '')
    return `${millions < 0 ? '−' : ''}${text}M`
}

/** ISK in billions with one decimal: `1.2B`. */
export function format_billions(value: number): string {
    return `${(value / 1e9).toFixed(1)}B`
}

/** `0.075` → `7.5%`. */
export function format_percent(fraction: number): string {
    return `${(fraction * 100).toFixed(1)}%`
}

/** Slots with up to one decimal: `1.7`, `4`. */
export function format_slots(slots: number): string {
    return String(Math.round(slots * 10) / 10)
}

/** EVE time (UTC) as HH:MM. */
export function eve_time(iso: string | null | undefined): string {
    if (!iso)
        return ''
    const date = new Date(iso)
    if (Number.isNaN(date.getTime()))
        return ''
    return date.toISOString().slice(11, 16)
}

// The range scale: signed square root of ISK in millions, from −10M to 50M,
// so a few-million reaction and a 40M one both read on one axis.
export const RANGE_LOW = -10e6
export const RANGE_HIGH = 50e6
export const RANGE_TICKS = [0, 5e6, 20e6, 40e6]

function signed_sqrt(value: number): number {
    return Math.sign(value) * Math.sqrt(Math.abs(value) / 1e6)
}

/** Position of an ISK value on the range scale, 0–100 (%). */
export function range_position(value: number): number {
    const clamped = Math.max(RANGE_LOW, Math.min(RANGE_HIGH, value))
    return (signed_sqrt(clamped) - signed_sqrt(RANGE_LOW))
        / (signed_sqrt(RANGE_HIGH) - signed_sqrt(RANGE_LOW)) * 100
}

export interface RangeMarks {
    band_left:  number;
    band_width: number;
    typical:    number;
    today:      number;
    /** The top of the band runs past the scale. */
    more:       boolean;
}

export function range_marks(p10: number, median: number, p90: number, today: number): RangeMarks {
    const low = range_position(p10)
    const high = range_position(p90)
    return {
        band_left: low,
        band_width: Math.max(high - low, 0.6),
        typical: range_position(median),
        today: range_position(today),
        more: p90 > RANGE_HIGH,
    }
}

/** Steady reactions shown in full: a typical day of 1M or more, or in the plan. */
export const STEADY_MIN_TYPICAL = 1e6
/** Swing reactions shown in full. */
export const SWINGS_SHOWN = 8

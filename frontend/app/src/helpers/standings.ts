// Standings toward the Minmatar Republic (#3191): red below 0, yellow at 0,
// green above, as the EVE client shows them (two decimals).

export type StandingTone = 'success' | 'warning' | 'danger'

function rounded(value: number): number {
    return Math.round(value * 100) / 100
}

export function standing_tone(value: number): StandingTone {
    const standing = rounded(value)
    if (standing > 0)
        return 'success'
    if (standing < 0)
        return 'danger'
    return 'warning'
}

export function format_standing(value: number | null | undefined): string {
    if (typeof value !== 'number')
        return '—'
    const standing = rounded(value)
    if (standing === 0)
        return '0.00'
    // ASCII minus, so the CSV export reads as a number in spreadsheets.
    return `${standing > 0 ? '+' : '-'}${Math.abs(standing).toFixed(2)}`
}

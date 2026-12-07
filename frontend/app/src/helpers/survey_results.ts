// How the survey results page orders and colours a question's options (#3409).

const is_na = (option: string) => option.trim().toLowerCase() === 'n/a'

/** Red at the bottom of a rating, through yellow, to green at the top. Mixed
 * from the site tokens, so color-blind mode swaps the red and green with them. */
export function rating_color(fraction: number): string {
    const f = Math.min(1, Math.max(0, fraction))
    if (f <= 0.5) return `color-mix(in srgb, var(--fleet-yellow) ${Math.round(f * 200)}%, var(--fleet-red))`
    return `color-mix(in srgb, var(--green) ${Math.round((f - 0.5) * 200)}%, var(--fleet-yellow))`
}

/** Colour for one option: a `rating` runs red to green in the order given, a
 * `diverging` scale is green in the middle and reddens toward both ends, N/A is
 * faded, and a question with no scale draws every option yellow. */
export function option_color(options: string[], option: string, kind = 'rating'): string {
    if (kind !== 'rating' && kind !== 'diverging') return 'var(--fleet-yellow)'
    if (is_na(option)) return 'var(--faded)'
    const scored = options.filter((o) => !is_na(o))
    const last = scored.length - 1
    const i = scored.indexOf(option)
    if (kind === 'diverging') return rating_color(last > 0 ? 1 - Math.abs(i - last / 2) / (last / 2) : 1)
    return rating_color(last > 0 ? i / last : 0.5)
}

/** The options a question was asked with, then any other answer that was
 * given (a write-in choice, an option since removed). With no options it is
 * the answers alone: numbers ascending, N/A last, anything else as found. */
export function ordered_options(asked: string[] | undefined, answered: string[]): string[] {
    const options = [...(asked || [])]
    const extra = answered.filter((o) => !options.includes(o))
    if (asked?.length) return [...options, ...extra]
    const numeric = (o: string) => o.trim() !== '' && !isNaN(Number(o))
    const numbers = extra.filter(numeric).sort((a, b) => Number(a) - Number(b))
    const words = extra.filter((o) => !numeric(o) && !is_na(o))
    return [...numbers, ...words, ...extra.filter(is_na)]
}

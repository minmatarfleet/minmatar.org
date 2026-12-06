// Ordering and colours for the survey results charts (/surveys/<id>/results/).
// Options follow the order the survey asks them (1-5, then N/A) and share one
// red -> green scale built from tokens, so colour-blind mode swaps it too.

export interface ResultQuestion {
    type: string
    choices?: string[] | null
    scale_kind?: string | null
    distribution?: Record<string, number> | null
    rows?: Record<string, string> | null
}

export interface ResultBar {
    label: string
    count: number
    color: string
}

const SCALE_TYPES = ['scale5', 'agree', 'enps']
const NEUTRAL = 'var(--foreground)'
const PLAIN = 'var(--fleet-yellow)'

const is_na = (option: string) => option.trim().toLowerCase() === 'n/a'

// 0 = worst (red) -> 1 = best (green).
export function scale_color(frac: number): string {
    const pct = Math.round(Math.min(1, Math.max(0, frac)) * 100)
    return `color-mix(in oklch, var(--green) ${pct}%, var(--fleet-red))`
}

function rank(option: string): [number, number, string] {
    if (is_na(option)) return [2, 0, option]
    const n = Number(option)
    return Number.isFinite(n) ? [0, n, option] : [1, 0, option]
}

function compare_options(a: string, b: string): number {
    const [ga, na, la] = rank(a)
    const [gb, nb, lb] = rank(b)
    return ga - gb || na - nb || la.localeCompare(lb)
}

// The question's own choices first, then any answered option it no longer
// lists: numbers ascending, other labels, N/A last.
export function ordered_options(choices: string[] | null | undefined, seen: string[]): string[] {
    const listed = [...(choices ?? [])]
    const extra = [...new Set(seen)].filter((o) => !listed.includes(o)).sort(compare_options)
    if (listed.length === 0) return extra
    return [...listed, ...extra]
}

export function option_color(kind: string | null | undefined, options: string[], option: string): string {
    if (kind === 'rating') {
        if (is_na(option)) return NEUTRAL
        const scored = options.filter((o) => !is_na(o))
        const i = scored.indexOf(option)
        return scale_color(scored.length > 1 ? i / (scored.length - 1) : 1)
    }
    if (kind === 'diverging') {
        // The middle is ideal (green); both ends fade to red equally.
        const center = (options.length - 1) / 2
        if (center <= 0) return scale_color(1)
        return scale_color(1 - Math.abs(options.indexOf(option) - center) / center)
    }
    return PLAIN
}

function with_colors(kind: string | null | undefined, options: string[], count_of: (o: string) => number): ResultBar[] {
    return options.map((label) => ({ label, count: count_of(label), color: option_color(kind, options, label) }))
}

// Bars for a scale, choice or diverging question.
export function result_bars(q: ResultQuestion): ResultBar[] {
    const dist = q.distribution ?? {}
    if (SCALE_TYPES.includes(q.type)) {
        const top = q.type === 'enps' ? 10 : 5
        const bottom = q.type === 'enps' ? 0 : 1
        const values = Array.from({ length: top - bottom + 1 }, (_, i) => `${bottom + i}`)
        return with_colors('rating', values, (o) => dist[o] ?? 0)
    }
    const options = ordered_options(q.choices, Object.keys(dist))
    return with_colors(q.scale_kind, options, (o) => dist[o] ?? 0)
}

// Bars per matrix row ({row key: bars}), every row listing every option.
export function matrix_result_rows(q: ResultQuestion): Record<string, ResultBar[]> {
    const dist = q.distribution ?? {}
    const seen: string[] = []
    const row_keys: string[] = Object.keys(q.rows ?? {})
    for (const key of Object.keys(dist)) {
        const [row_key, option] = key.split('|')
        if (!option) continue
        seen.push(option)
        if (!row_keys.includes(row_key)) row_keys.push(row_key)
    }
    const options = ordered_options(q.choices, seen)
    const kind = q.scale_kind || 'rating'
    const out: Record<string, ResultBar[]> = {}
    for (const row_key of row_keys) {
        out[row_key] = with_colors(kind, options, (o) => dist[`${row_key}|${o}`] ?? 0)
    }
    return out
}

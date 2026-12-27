/**
 * The Mining group's monthly goal is stored in m³ and typed and shown in
 * millions of m³: nobody should have to count nine digits.
 */
const MILLION = 1_000_000

/** A typed number of millions as m³, or null when it isn't a positive one. */
export function goal_from_millions(value: FormDataEntryValue | null): number | null {
    const millions = Number(String(value ?? '').trim() || NaN)
    if (!Number.isFinite(millions) || millions <= 0) return null
    return Math.round(millions * MILLION)
}

export function goal_in_millions(m3: number | null): string {
    return m3 == null ? '' : String(Math.round(m3 / (MILLION / 10)) / 10)
}

/**
 * What the Mining group's Activity tab says, worked out from the API's month
 * (docs/tribes/mining-leaderboard.md). The component only words and draws it.
 */

export const MINING_GROUP_CODE = 'supply.mining'

/** Ore volume, short: 112.7M, 600k, 950. */
export function format_m3(value: number): string {
    if (Math.round(value / 1000) >= 1000) return `${Math.round(value / 100_000) / 10}M`
    if (value >= 1000) return `${Math.round(value / 1000)}k`
    return String(Math.round(value))
}

/** Where a signed-out visitor logs in to apply; nobody can apply to an invite-only group. */
export function apply_login_href(signed_in: boolean, invite_only: boolean, login_href: string): string | null {
    return signed_in || invite_only ? null : login_href
}

export function goal_percent(total: number, goal: number): number {
    return goal > 0 ? Math.min(100, Math.max(0, (total / goal) * 100)) : 0
}

/** Days after `today` (YYYY-MM-DD) in `month` (YYYY-MM); null for another month. */
export function days_left(month: string, today: string): number | null {
    if (!today.startsWith(month)) return null
    const [year, number] = month.split('-').map(Number)
    return new Date(Date.UTC(year, number, 0)).getUTCDate() - Number(today.slice(8, 10))
}

export interface YouState {
    kind:    'no_access' | 'no_previous' | 'behind' | 'ahead'
    /** m³ short of, or past, the whole month before. */
    amount:  number
    percent: number | null
}

export function you_state(you: { mined_m3: number, previous_m3: number, has_mining_access: boolean }): YouState {
    if (!you.has_mining_access) return { kind: 'no_access', amount: 0, percent: null }
    if (!you.previous_m3) return { kind: 'no_previous', amount: 0, percent: null }
    const difference = you.mined_m3 - you.previous_m3
    return {
        kind: difference > 0 ? 'ahead' : 'behind',
        amount: Math.abs(difference),
        percent: goal_percent(you.mined_m3, you.previous_m3),
    }
}

export interface ListRow<T> {
    user_id:      number
    name:         string
    character_id: number | null
    value:        T
    place:        number | null
    is_you:       boolean
}

/** A list's top rows, with the viewer's own row marked or added below. */
export function list_rows<T>(
    rows: { user_id: number, name: string, character_id: number | null, value: T }[],
    you: { user_id: number, place: number | null, value: T } | null,
): ListRow<T>[] {
    // Nobody has anything yet: say so, don't list the viewer alone with zero.
    if (rows.length === 0) return []
    const listed: ListRow<T>[] = rows.map((row, index) => ({
        ...row,
        place: index + 1,
        is_you: row.user_id === you?.user_id,
    }))
    if (you && !listed.some((row) => row.is_you))
        listed.push({ ...you, name: '', character_id: null, is_you: true })
    return listed
}

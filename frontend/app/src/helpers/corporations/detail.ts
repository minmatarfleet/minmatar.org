import type { CorporationActivityFocus, CorporationMemberDetails, TimezoneTag } from '@dtypes/api.minmatar.org'
import { TIMEZONE_FILTERS, timezone_matches, timezone_rank } from '@helpers/timezones'
import { csv_cell } from '@helpers/csv'

// Keep in step with corporation_slug in backend/eveonline/helpers/corporations/slugs.py.
export function corporation_slug(name: string | null | undefined): string {
    return (name ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
}

// Readable name URL; falls back to the ID when a name has no ASCII letters or digits.
export function corporation_path(corporation_id: number, name?: string | null): string {
    return `/alliance/corporations/${corporation_slug(name) || corporation_id}/`
}

/** Set on the way in from Our corporations: only then does a corporation's page have the switcher. */
export const BROWSE_PARAM = 'browse'
const BROWSE_CORPORATIONS = 'corporations'

/** A corporation's page, opened from Our corporations or its switcher. */
export function browsing_corporations_path(path: string): string {
    return `${path}?${BROWSE_PARAM}=${BROWSE_CORPORATIONS}`
}

export function is_browsing_corporations(params: URLSearchParams): boolean {
    return params.get(BROWSE_PARAM) === BROWSE_CORPORATIONS
}

/** Where a pilot applies to the corporation, and where signing in to apply brings them back to. */
export function corporation_apply_path(corporation_id: number, name?: string | null): string {
    return `${corporation_path(corporation_id, name)}apply/`
}

/** The corporation (name slug or ID) whose application a return path opens, or null for any other page. Links to the old Apply tab (#apply) still count. */
export function applying_to_corporation(return_path: string | null | undefined): string | null {
    return return_path?.match(/\/alliance\/corporations\/([a-z0-9-]+)\/?(?:\/apply\/?(?:[?#].*)?|(?:\?[^#]*)?#apply)$/)?.[1] ?? null
}

export const MEMBER_SORTS = ['fleets', 'kills', 'voice', 'timezone', 'name', 'status', 'joined', 'last', 'mined', 'buyback', 'last_mined', 'mining_fleets', 'last_active'] as const
export type MemberSortMetric = typeof MEMBER_SORTS[number]
export const MEMBER_SORT_DIRECTIONS = ['asc', 'desc'] as const
export type MemberSortDirection = typeof MEMBER_SORT_DIRECTIONS[number]

// What a column sorts by first: names, statuses and timezones A→Z, numbers and
// dates biggest or most recent first, time in corp longest first.
export const MEMBER_SORT_DEFAULT_DIRECTION: Record<MemberSortMetric, MemberSortDirection> = {
    fleets: 'desc',
    kills: 'desc',
    voice: 'desc',
    timezone: 'asc',
    name: 'asc',
    status: 'asc',
    joined: 'desc',
    last: 'desc',
    mined: 'desc',
    buyback: 'desc',
    last_mined: 'desc',
    mining_fleets: 'desc',
    last_active: 'desc',
}

// What the Members tab measures (#3266): the corporation's activity_focus.
export type MemberActivityFocus = CorporationActivityFocus['activity_focus']
export const MEMBER_FOCUSES = ['pvp', 'mining', 'both'] as const satisfies readonly MemberActivityFocus[]

/** A focus from a query string or form value; PvP for anything else. */
export function parse_member_focus(value: FormDataEntryValue | string | null | undefined): MemberActivityFocus {
    return MEMBER_FOCUSES.find((focus) => focus === value) ?? 'pvp'
}

/** Every sort a focus offers, in the order the Filters menu lists them. */
export function member_sorts(focus: MemberActivityFocus): MemberSortMetric[] {
    switch (focus) {
        case 'mining':
            return ['mined', 'buyback', 'last_mined', 'mining_fleets', 'voice', 'timezone', 'joined', 'status', 'name']
        case 'both':
            return ['fleets', 'kills', 'last', 'mined', 'buyback', 'last_mined', 'last_active', 'voice', 'timezone', 'joined', 'status', 'name']
        default:
            return ['fleets', 'kills', 'last', 'voice', 'timezone', 'joined', 'status', 'name']
    }
}

export interface MemberColumns {
    /** The number with a bar for each week. */
    main:   'fleets' | 'mined'
    /** Follows the sort (#4066): sorted by voice, it shows voice. */
    third:  MemberSortMetric
    last:   'last' | 'last_mined'
    /** The one number a phone has room for. */
    lead:   MemberSortMetric
}

/** The three columns after Pilot, for the corporation's focus and the sort. Both is the combat list. */
export function member_columns(focus: MemberActivityFocus, sort: MemberSortMetric): MemberColumns {
    const [main, last, usual] = focus === 'mining'
        ? ['mined', 'last_mined', 'buyback'] as const
        : ['fleets', 'last', 'kills'] as const
    const has_column = sort === 'name' || sort === main || sort === last
    return { main, last, third: has_column ? usual : sort, lead: has_column ? main : sort }
}

/** The view a viewer gets: the corporation's focus when they may see the
 *  mining and buyback figures, otherwise PvP (those fields read null for them). */
export function member_view_focus(focus: MemberActivityFocus, can_view_economics: boolean): MemberActivityFocus {
    return can_view_economics ? focus : 'pvp'
}

// The Members tab's loader slot on the corporation page. Saving Settings ›
// Members view swaps a fresh loader into it (hx-swap-oob), so the tab shows
// the new columns without a reload.
export const CORPORATION_MEMBERS_SLOT_ID = 'corporation-members-slot'

/** The Members table partial for a view (focus is left out for PvP). */
export function corporation_members_partial_url(
    translate_path: (path: string) => string,
    corporation_id: number,
    focus: MemberActivityFocus,
): string {
    const params = new URLSearchParams({ corporation_id: String(corporation_id) })
    if (focus !== 'pvp')
        params.set('focus', focus)
    return translate_path(`/partials/corporation_members_table_component/?${params}`)
}

/** The sort a focus opens on. */
export const member_default_sort = (focus: MemberActivityFocus): MemberSortMetric =>
    focus === 'mining' ? 'mined' : 'fleets'

// Trials first: they're the ones leadership acts on.
const STATUS_SORT_RANK: Record<string, number> = { trial: 0, active: 1, on_leave: 2 }

export const MEMBER_PAGE_SIZE = 25

export interface CorporationMemberPortrait {
    character_id: number
    character_name: string
}

export interface CorporationMemberAlt extends CorporationMemberPortrait {
    exempt: boolean
    esi_suspended: boolean
    // The owner has to log in again (the token stopped working or is gone).
    needs_readd?: boolean
    registered?: boolean
    token_level?: string
    // Toward the Minmatar Republic; null until the character's standings were read.
    minmatar_standing?: number | null
}

export interface CorporationMemberRow {
    character_id: number
    character_name: string
    user_name: string | null
    exempt: boolean
    esi_suspended: boolean
    // The main (this row's character) needs re-adding.
    needs_readd: boolean
    // Characters of this person to re-add, the main included.
    readd_count: number
    alts: CorporationMemberAlt[]
    primary: CorporationMemberPortrait | null
    registered: boolean
    token_count: number
    fleets_90d: number
    kills_90d: number
    voice_hours_90d: number
    // The person's timezone tag (alts share one account, so one tag).
    timezone: TimezoneTag | null
    community_status: string | null
    // Characters the viewer may not see; only their count is known.
    hidden_character_count: number
    // Belongs to a site account. Rows with hidden characters omit the
    // username, so they carry this flag instead.
    linked: boolean
    token_level: string
    // The main character itself has an ESI token (registered covers any character).
    main_registered: boolean
    corp_joined_at: string | null
    last_fleet_at: string | null
    weekly_fleets: number[]
    top_hull_id: number | null
    top_hull_name: string | null
    tribe_groups: string[]
    status_history: { to_status: string, changed_at: string }[]
    trial_ready: boolean
    // The viewer may promote them: the pilot's main decides, not this corporation.
    can_promote: boolean
    // CEO and directors: someone on this account has alliance history (#3198).
    has_alliance_history: boolean
    trial_reason: string | null
    // The main's standing toward the Minmatar Republic (alts carry their own).
    minmatar_standing?: number | null

    // Mining and buyback (#3266), per person. null: not computed yet, or
    // the viewer may not see the figures. Show "—", never 0.
    mined_m3_90d: number | null
    weekly_mined_m3: number[]
    mining_days_90d: number | null
    mining_fleets_90d: number | null
    last_mined_at: string | null
    // Some character's token can read the mining ledger.
    mining_scope: boolean
    buyback_contracts_90d: number | null
    buyback_isk_90d: number | null
    buyback_m3_90d: number | null
    last_buyback_at: string | null
    last_active_at: string | null
    // Flagged as a dual citizen, and whether they linked that character.
    dual_citizen: CorporationMemberDetails['dual_citizen']
}

// Who to look at. Needs attention lists its pilots by problem (MEMBER_ATTENTION_GROUPS).
export const MEMBER_VIEWS = ['all', 'flying', 'quiet', 'new', 'attention'] as const
export type MemberView = typeof MEMBER_VIEWS[number]
export const MEMBER_ATTENTION_GROUPS = ['ready', 'dual', 'unlinked', 'esi', 'standing', 'no_mining'] as const
export type MemberAttentionGroup = typeof MEMBER_ATTENTION_GROUPS[number]
export const FLYING_MIN_FLEETS = 3
// Mining focus: a pilot who mined on this many days, or flew this many
// mining fleets, in 90 days is flying.
export const FLYING_MIN_MINING_DAYS = 3
export const FLYING_MIN_MINING_FLEETS = 3
export const NEW_MEMBER_DAYS = 90

export type MemberAttention = 'esi_suspended' | 'no_account' | 'token_missing' | 'trial_ready'

export const MEMBER_TIMEZONE_FILTERS = TIMEZONE_FILTERS
export const MEMBER_STATUS_FILTERS = ['active', 'trial', 'on_leave', 'alumni', 'none'] as const
export type MemberStatusFilter = typeof MEMBER_STATUS_FILTERS[number]
// Linked = the character belongs to a site account; "not linked" are in-game
// members nobody has registered yet.
export const MEMBER_ACCOUNT_FILTERS = ['linked', 'unlinked', 'all'] as const
export type MemberAccountFilter = typeof MEMBER_ACCOUNT_FILTERS[number]

export interface MemberFilters {
    query: string
    view?: MemberView | null
    // What Flying and Quiet measure (#3266); PvP when unset.
    focus?: MemberActivityFocus
    registered_only?: boolean
    timezone?: typeof MEMBER_TIMEZONE_FILTERS[number] | null
    status?: string | null
    account?: MemberAccountFilter | null
}

export function member_filter_value<T extends string>(
    value: string | null,
    allowed: readonly T[],
): T | null {
    return value && (allowed as readonly string[]).includes(value) ? value as T : null
}

export function corporation_member_page(value: string | null): number {
    const parsed = Number.parseInt(value ?? '', 10)
    if (!Number.isFinite(parsed) || parsed < 1)
        return 1
    return parsed
}

function group_key(member: CorporationMemberDetails): string | null {
    if (member.primary_character_id)
        return `primary:${member.primary_character_id}`
    const user_name = member.user_name?.trim()
    if (user_name)
        return `user:${user_name}`
    return null
}

function by_activity(a: CorporationMemberDetails, b: CorporationMemberDetails): number {
    return b.fleets_90d - a.fleets_90d
        || b.kills_90d - a.kills_90d
        || a.character_name.localeCompare(b.character_name)
}

function person_timezone(group: CorporationMemberDetails[]): TimezoneTag | null {
    return group.find((member) => member.timezone?.brackets?.length)?.timezone
        ?? group.find((member) => member.timezone)?.timezone
        ?? null
}

function sum_hours(values: number[]): number {
    const total = values.reduce((sum, value) => sum + value, 0)
    return Math.round(total * 10) / 10
}

function collapse_group(group: CorporationMemberDetails[]): CorporationMemberRow {
    const primary_id = group.find((member) => member.primary_character_id)?.primary_character_id ?? null
    const primary_name = group.find((member) => member.primary_character_name)?.primary_character_name ?? null
    const in_corp_primary = primary_id == null
        ? undefined
        : group.find((member) => member.character_id === primary_id)
    const main = in_corp_primary ?? [...group].sort(by_activity)[0]
    const alts = group
        .filter((member) => member.character_id !== main.character_id)
        .sort((a, b) => a.character_name.localeCompare(b.character_name))
        .map((member) => ({
            character_id: member.character_id,
            character_name: member.character_name,
            exempt: member.exempt,
            esi_suspended: member.esi_suspended,
            needs_readd: member_needs_readd(member),
            registered: member.registered,
            token_level: member.token_level,
            minmatar_standing: member.minmatar_standing ?? null,
        }))
    const primary_in_roster = primary_id != null && (
        primary_id === main.character_id
        || alts.some((alt) => alt.character_id === primary_id)
    )
    const primary = primary_id != null && primary_name && !primary_in_roster
        ? { character_id: primary_id, character_name: primary_name }
        : null
    return {
        character_id: main.character_id,
        character_name: main.character_name,
        user_name: group.find((member) => member.user_name)?.user_name ?? null,
        exempt: main.exempt,
        esi_suspended: main.esi_suspended,
        needs_readd: member_needs_readd(main),
        readd_count: group.filter(member_needs_readd).length,
        alts,
        primary,
        registered: group.some((member) => member.registered),
        token_count: group.reduce((sum, member) => sum + member.token_count, 0),
        // The API counts each fleet once per person; older payloads only per character.
        fleets_90d: person_fleets(group) ?? group.reduce((sum, member) => sum + member.fleets_90d, 0),
        kills_90d: group.reduce((sum, member) => sum + member.kills_90d, 0),
        voice_hours_90d: sum_hours(group.map((member) => member.voice_hours_90d)),
        timezone: person_timezone(group),
        community_status: group.find((member) => member.community_status)?.community_status ?? null,
        hidden_character_count: group.reduce((sum, member) => sum + (member.hidden_character_count ?? 0), 0),
        linked: group.some((member) => Boolean(member.user_name) || Boolean(member.characters_hidden)),
        token_level: main.token_level ?? '',
        main_registered: main.registered,
        corp_joined_at: earliest(group.map((member) => member.corp_joined_at)),
        last_fleet_at: latest(group.map((member) => member.last_fleet_at)),
        weekly_fleets: group.find((member) => member.weekly_fleets?.length)?.weekly_fleets ?? [],
        top_hull_id: main.top_hull_id ?? group.find((member) => member.top_hull_id)?.top_hull_id ?? null,
        top_hull_name: main.top_hull_name ?? group.find((member) => member.top_hull_name)?.top_hull_name ?? null,
        tribe_groups: group.find((member) => member.tribe_groups?.length)?.tribe_groups ?? [],
        status_history: group.find((member) => member.status_history?.length)?.status_history ?? [],
        trial_ready: group.some((member) => Boolean(member.trial_ready)),
        can_promote: group.some((member) => Boolean(member.can_promote)),
        has_alliance_history: group.some((member) => Boolean(member.has_alliance_history)),
        trial_reason: group.find((member) => member.trial_reason)?.trial_reason ?? null,
        minmatar_standing: main.minmatar_standing ?? null,
        // Already per person, repeated on each character; null when no
        // character has the figure (not computed yet, or hidden from the viewer).
        mined_m3_90d: person_max(group.map((member) => member.mined_m3_90d)),
        weekly_mined_m3: group.find((member) => member.weekly_mined_m3?.length)?.weekly_mined_m3 ?? [],
        mining_days_90d: person_max(group.map((member) => member.mining_days_90d)),
        mining_fleets_90d: person_max(group.map((member) => member.mining_fleets_90d)),
        last_mined_at: latest(group.map((member) => member.last_mined_at)),
        mining_scope: group.some((member) => Boolean(member.mining_scope)),
        buyback_contracts_90d: person_max(group.map((member) => member.buyback_contracts_90d)),
        buyback_isk_90d: person_max(group.map((member) => member.buyback_isk_90d)),
        buyback_m3_90d: person_max(group.map((member) => member.buyback_m3_90d)),
        last_buyback_at: latest(group.map((member) => member.last_buyback_at)),
        last_active_at: latest(group.map((member) => member.last_active_at)),
        dual_citizen: group.find((member) => member.dual_citizen)?.dual_citizen ?? null,
    }
}

function person_max(values: (number | null | undefined)[]): number | null {
    const present = values.filter((value): value is number => typeof value === 'number')
    return present.length > 0 ? Math.max(...present) : null
}

function earliest(values: (string | null | undefined)[]): string | null {
    const present = values.filter((value): value is string => Boolean(value)).sort()
    return present[0] ?? null
}

function latest(values: (string | null | undefined)[]): string | null {
    const present = values.filter((value): value is string => Boolean(value)).sort()
    return present.at(-1) ?? null
}

function person_fleets(group: CorporationMemberDetails[]): number | null {
    const values = group
        .map((member) => member.person_fleets_90d)
        .filter((value): value is number => typeof value === 'number')
    return values.length > 0 ? Math.max(...values) : null
}

// An older API sends no needs_readd; a suspended token was all it knew.
function member_needs_readd(member: CorporationMemberDetails): boolean {
    return member.needs_readd ?? member.esi_suspended
}

// The person's lowest Minmatar standing over the characters whose standings
// were read; null when none were (#3191).
export function corporation_member_lowest_standing(row: CorporationMemberRow): number | null {
    const values = [row.minmatar_standing, ...row.alts.map((alt) => alt.minmatar_standing)]
        .filter((value): value is number => typeof value === 'number')
    return values.length > 0 ? Math.min(...values) : null
}

// A linked person with a character the site holds no ESI token for.
export function corporation_member_token_missing(row: CorporationMemberRow): boolean {
    if (!row.linked || row.hidden_character_count > 0)
        return false
    return !row.main_registered || row.alts.some((alt) => alt.registered === false)
}

// The one thing to flag on a row, most urgent first.
export function corporation_member_attention(row: CorporationMemberRow): MemberAttention | null {
    if (row.readd_count > 0 || row.esi_suspended || row.alts.some((alt) => alt.esi_suspended))
        return 'esi_suspended'
    if (!row.linked)
        return 'no_account'
    if (corporation_member_token_missing(row))
        return 'token_missing'
    if (row.trial_ready)
        return 'trial_ready'
    return null
}

// Flying and Quiet measure what the Members tab measures (#3266). Mining
// figures that are null (not computed, or hidden) count as unknown: such a
// pilot is neither flying nor quiet by mining.
function flying_pvp(row: CorporationMemberRow): boolean {
    return row.fleets_90d >= FLYING_MIN_FLEETS
}

function flying_mining(row: CorporationMemberRow): boolean {
    return (row.mining_days_90d ?? 0) >= FLYING_MIN_MINING_DAYS
        || (row.mining_fleets_90d ?? 0) >= FLYING_MIN_MINING_FLEETS
}

function quiet_mining(row: CorporationMemberRow): boolean {
    return row.mining_days_90d === 0 && (row.mining_fleets_90d ?? 0) === 0
}

export function corporation_member_in_view(
    row: CorporationMemberRow,
    view: MemberView,
    now: Date = new Date(),
    focus: MemberActivityFocus = 'pvp',
): boolean {
    switch (view) {
        case 'all':
            return row.linked
        case 'flying':
            if (!row.linked)
                return false
            if (focus === 'mining')
                return flying_mining(row)
            if (focus === 'both')
                return flying_pvp(row) || flying_mining(row)
            return flying_pvp(row)
        case 'quiet':
            if (!row.linked)
                return false
            if (focus === 'mining')
                return quiet_mining(row)
            if (focus === 'both')
                return row.fleets_90d === 0 && quiet_mining(row)
            return row.fleets_90d === 0
        case 'new': {
            const days = days_since(row.corp_joined_at, now)
            return row.linked && days !== null && days <= NEW_MEMBER_DAYS
        }
        case 'attention':
            return attention_groups_of(focus).some((group) => corporation_member_in_attention_group(row, group))
        default: {
            const unexpected: never = view
            return unexpected
        }
    }
}

// Sharing the mining ledger only matters where the tab measures mining.
function attention_groups_of(focus: MemberActivityFocus): MemberAttentionGroup[] {
    return MEMBER_ATTENTION_GROUPS.filter((group) => group !== 'no_mining' || focus !== 'pvp')
}

export function corporation_member_in_attention_group(row: CorporationMemberRow, group: MemberAttentionGroup): boolean {
    switch (group) {
        case 'ready':
            return row.trial_ready
        case 'dual':
            return row.dual_citizen?.linked === false
        case 'unlinked':
            return !row.linked
        case 'esi':
            return row.readd_count > 0 || row.esi_suspended || row.alts.some((alt) => alt.esi_suspended)
        case 'standing':
            return (corporation_member_lowest_standing(row) ?? 0) < 0
        case 'no_mining':
            return row.linked && !row.mining_scope
        default: {
            const unexpected: never = group
            return unexpected
        }
    }
}

const is_away = (row: CorporationMemberRow) => row.community_status === 'on_leave' || row.community_status === 'alumni'

/**
 * Needs attention: the rows under each problem they have, so a pilot with two
 * is listed twice. Rows keep their order, with two exceptions: Negative standing
 * has the lowest first, and Re-add has the pilots a leader can chase first (On
 * Leave and alumni pilots' tasks are paused). Problems nobody has are left out.
 */
export function member_attention_groups(
    rows: CorporationMemberRow[],
    focus: MemberActivityFocus,
): { group: MemberAttentionGroup, rows: CorporationMemberRow[] }[] {
    return attention_groups_of(focus)
        .map((group) => {
            const members = rows.filter((row) => corporation_member_in_attention_group(row, group))
            if (group === 'standing')
                members.sort((a, b) => (corporation_member_lowest_standing(a) ?? 0) - (corporation_member_lowest_standing(b) ?? 0))
            if (group === 'esi')
                members.sort((a, b) => Number(is_away(a)) - Number(is_away(b)))
            return { group, rows: members }
        })
        .filter(({ rows: members }) => members.length > 0)
}

/** Time since a date in calendar years, months and days (UTC); null without a date. */
export function tenure_parts(iso: string | null | undefined, now: Date = new Date()): { years: number, months: number, days: number } | null {
    const from = iso ? new Date(iso) : null
    if (!from || Number.isNaN(from.getTime()))
        return null
    if (from >= now)
        return { years: 0, months: 0, days: 0 }
    // The same day `count` months on, or that month's last day when it is shorter.
    const after_months = (count: number) => {
        const month_end = new Date(Date.UTC(from.getUTCFullYear(), from.getUTCMonth() + count + 1, 0)).getUTCDate()
        return Date.UTC(from.getUTCFullYear(), from.getUTCMonth() + count, Math.min(from.getUTCDate(), month_end))
    }
    const today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())
    let months = (now.getUTCFullYear() - from.getUTCFullYear()) * 12 + now.getUTCMonth() - from.getUTCMonth()
    if (after_months(months) > today)
        months -= 1
    return {
        years: Math.floor(months / 12),
        months: months % 12,
        days: Math.round((today - after_months(months)) / 86_400_000),
    }
}

export function days_since(iso: string | null | undefined, now: Date = new Date()): number | null {
    if (!iso)
        return null
    const then = new Date(iso).getTime()
    if (Number.isNaN(then))
        return null
    return Math.max(0, Math.floor((now.getTime() - then) / 86_400_000))
}

export function corporation_member_primary(row: CorporationMemberRow): CorporationMemberPortrait {
    if (row.primary)
        return row.primary
    return {
        character_id: row.character_id,
        character_name: row.character_name,
    }
}

export function corporation_member_characters(row: CorporationMemberRow): CorporationMemberAlt[] {
    const primary_id = corporation_member_primary(row).character_id
    const characters: CorporationMemberAlt[] = []
    if (row.character_id !== primary_id) {
        characters.push({
            character_id: row.character_id,
            character_name: row.character_name,
            exempt: row.exempt,
            esi_suspended: row.esi_suspended,
            needs_readd: row.needs_readd,
            minmatar_standing: row.minmatar_standing ?? null,
        })
    }
    for (const alt of row.alts) {
        if (alt.character_id !== primary_id && alt.character_id !== row.character_id)
            characters.push(alt)
    }
    return characters.sort((a, b) => a.character_name.localeCompare(b.character_name))
}

export function group_corporation_members(
    members: CorporationMemberDetails[],
): CorporationMemberRow[] {
    const groups = new Map<string, CorporationMemberDetails[]>()
    const singles: CorporationMemberDetails[] = []
    for (const member of members) {
        const key = group_key(member)
        if (!key) {
            singles.push(member)
            continue
        }
        const group = groups.get(key) ?? []
        group.push(member)
        groups.set(key, group)
    }
    return [
        ...[...groups.values()].map(collapse_group),
        ...singles.map((member) => collapse_group([member])),
    ]
}

export function filter_corporation_member_rows(
    rows: CorporationMemberRow[],
    options: MemberFilters,
): CorporationMemberRow[] {
    const query = options.query.trim().toLowerCase()
    return rows.filter((row) => {
        if (options.view && !corporation_member_in_view(row, options.view, new Date(), options.focus))
            return false
        if (options.registered_only && !row.registered)
            return false
        if (options.account === 'linked' && !row.linked)
            return false
        if (options.account === 'unlinked' && row.linked)
            return false
        if (options.timezone && !timezone_matches(row.timezone, options.timezone))
            return false
        if (options.status === 'none' && row.community_status)
            return false
        if (options.status && options.status !== 'none' && row.community_status !== options.status)
            return false
        if (!query)
            return true
        const names = [
            row.character_name,
            row.primary?.character_name,
            ...row.alts.map((alt) => alt.character_name),
        ]
        return names.some((name) => name?.toLowerCase().includes(query))
    })
}

// Longer in the corp sorts higher.
function tenure_value(row: CorporationMemberRow): number | null {
    return row.corp_joined_at ? -Date.parse(row.corp_joined_at) : null
}

function last_fleet_time(row: CorporationMemberRow): number | null {
    return row.last_fleet_at ? Date.parse(row.last_fleet_at) : null
}

// Ascending order of one metric; null means the row has no value for it.
function sort_value(row: CorporationMemberRow, metric: MemberSortMetric): number | string | null {
    switch (metric) {
        case 'fleets': return row.fleets_90d
        case 'kills': return row.kills_90d
        case 'voice': return row.linked ? row.voice_hours_90d : null
        case 'timezone': return row.timezone?.brackets?.length ? timezone_rank(row.timezone) : null
        case 'name': return row.character_name.toLowerCase()
        case 'status': return row.community_status ? STATUS_SORT_RANK[row.community_status] ?? 3 : null
        case 'joined': return tenure_value(row)
        case 'last': return last_fleet_time(row)
        case 'mined': return row.mined_m3_90d
        case 'buyback': return row.buyback_isk_90d
        case 'last_mined': return row.last_mined_at ? Date.parse(row.last_mined_at) : null
        case 'mining_fleets': return row.mining_fleets_90d
        case 'last_active': return row.last_active_at ? Date.parse(row.last_active_at) : null
        default: {
            const unexpected: never = metric
            return unexpected
        }
    }
}

// Ties fall back to activity, then the name.
const SORT_TIEBREAKS: Record<MemberSortMetric, MemberSortMetric[]> = {
    fleets: ['kills'],
    kills: ['fleets'],
    voice: ['fleets'],
    timezone: [],
    name: [],
    status: ['fleets'],
    joined: [],
    last: [],
    mined: ['buyback'],
    buyback: ['mined'],
    last_mined: [],
    mining_fleets: ['mined'],
    last_active: [],
}

function compare_values(a: number | string, b: number | string): number {
    if (typeof a === 'string' && typeof b === 'string')
        return a.localeCompare(b)
    return (a as number) - (b as number)
}

/**
 * Sorts by `metric` in `direction` (its default direction when omitted).
 * Rows without a value (no join date, no fleet, no timezone) stay at the
 * bottom both ways; ties fall back to activity, then the name A→Z.
 */
export function sort_corporation_member_rows(
    rows: CorporationMemberRow[],
    metric: MemberSortMetric,
    direction: MemberSortDirection = MEMBER_SORT_DEFAULT_DIRECTION[metric],
): CorporationMemberRow[] {
    const sign = direction === 'asc' ? 1 : -1
    const sorted = [...rows]
    sorted.sort((a, b) => {
        const primary_a = sort_value(a, metric)
        const primary_b = sort_value(b, metric)
        if (primary_a === null || primary_b === null) {
            if (primary_a !== primary_b)
                return primary_a === null ? 1 : -1
        } else {
            const primary = compare_values(primary_a, primary_b)
            if (primary !== 0)
                return sign * primary
        }
        for (const tiebreak of SORT_TIEBREAKS[metric]) {
            const tie = compare_values(sort_value(a, tiebreak) ?? 0, sort_value(b, tiebreak) ?? 0)
            if (tie !== 0)
                return sign * tie
        }
        return a.character_name.localeCompare(b.character_name)
    })
    return sorted
}

export function paginate_corporation_member_rows<T>(
    items: T[],
    page: number,
    page_size = MEMBER_PAGE_SIZE,
) {
    const total = items.length
    const total_pages = Math.max(1, Math.ceil(total / page_size))
    const current = Math.min(Math.max(1, page), total_pages)
    const start = (current - 1) * page_size
    return {
        page: current,
        page_size,
        total,
        total_pages,
        rows: items.slice(start, start + page_size),
    }
}

export interface MemberRosterParams extends MemberFilters {
    view: MemberView
    focus: MemberActivityFocus
    sort: MemberSortMetric
    direction: MemberSortDirection
    page: number
    // Export only these characters (row character ids), when set.
    ids: number[]
}

// One parser for the table partial and the CSV export, so both filter alike.
export function parse_member_params(params: URLSearchParams, focus: MemberActivityFocus = 'pvp'): MemberRosterParams {
    const sort = member_filter_value(params.get('sort'), MEMBER_SORTS) ?? member_default_sort(focus)
    return {
        query: (params.get('q') ?? '').trim().slice(0, 80),
        timezone: member_filter_value(params.get('tz'), MEMBER_TIMEZONE_FILTERS),
        status: member_filter_value(params.get('status'), MEMBER_STATUS_FILTERS),
        view: member_filter_value(params.get('view'), MEMBER_VIEWS) ?? 'all',
        focus,
        sort,
        direction: member_filter_value(params.get('dir'), MEMBER_SORT_DIRECTIONS) ?? MEMBER_SORT_DEFAULT_DIRECTION[sort],
        page: corporation_member_page(params.get('page')),
        ids: (params.get('ids') ?? '')
            .split(',')
            .map((value) => Number.parseInt(value, 10))
            .filter((value) => Number.isFinite(value) && value > 0),
    }
}

export function build_member_roster(
    rows: CorporationMemberRow[],
    params: MemberRosterParams,
): CorporationMemberRow[] {
    const filtered = filter_corporation_member_rows(rows, params)
    const picked = params.ids.length > 0
        ? filtered.filter((row) => params.ids.includes(row.character_id))
        : filtered
    return sort_corporation_member_rows(picked, params.sort, params.direction)
}

// Spreadsheet readers get words, not codes.
const ATTENTION_CSV_LABELS: Record<string, string> = {
    esi_suspended: 'Log in with EVE again',
    no_account: 'No site account',
    token_missing: 'No ESI token',
    trial_ready: 'Trial bar met',
}

// Mining and buyback columns for the Mining and Both views (#3266); empty
// cells where the figure is null.
const MINING_CSV_HEADER = [
    'Mined m3 (90d)', 'Mining days (90d)', 'Mining fleets (90d)', 'Last mined',
    'Buyback ISK (90d)', 'Buyback contracts (90d)', 'Last buyback', 'No mining access',
]

function mining_csv_cells(row: CorporationMemberRow): (string | number | null)[] {
    return [
        row.mined_m3_90d === null ? null : Math.round(row.mined_m3_90d),
        row.mining_days_90d,
        row.mining_fleets_90d,
        row.last_mined_at?.slice(0, 10) ?? '',
        row.buyback_isk_90d,
        row.buyback_contracts_90d,
        row.last_buyback_at?.slice(0, 10) ?? '',
        row.linked && !row.mining_scope ? 'yes' : '',
    ]
}

export function corporation_members_csv(rows: CorporationMemberRow[], focus: MemberActivityFocus = 'pvp'): string {
    const mining = focus !== 'pvp'
    const header = [
        'Pilot', 'Alts', 'Status', 'In corp since', 'Fleets (90d)', 'Kills (90d)',
        'Voice hours (90d)', 'Last fleet', 'Timezone', 'Attention', 'Linked',
        ...(mining ? MINING_CSV_HEADER : []),
    ]
    const lines = rows.map((row) => {
        const primary = corporation_member_primary(row)
        const alts = row.hidden_character_count > 0
            ? String(row.hidden_character_count)
            : corporation_member_characters(row).map((alt) => alt.character_name).join('; ')
        return [
            primary.character_name,
            alts,
            row.community_status ?? '',
            row.corp_joined_at?.slice(0, 10) ?? '',
            row.fleets_90d,
            row.kills_90d,
            row.linked ? row.voice_hours_90d : '',
            row.last_fleet_at?.slice(0, 10) ?? '',
            (row.timezone?.brackets ?? []).join(' '),
            ATTENTION_CSV_LABELS[corporation_member_attention(row) ?? ''] ?? '',
            row.linked ? 'yes' : 'no',
            ...(mining ? mining_csv_cells(row) : []),
        ].map(csv_cell).join(',')
    })
    return [header.join(','), ...lines].join('\n') + '\n'
}

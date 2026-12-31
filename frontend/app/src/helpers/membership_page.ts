import type { MembershipQueueRow, TribeInvitation } from '@dtypes/api.minmatar.org'
import { answered_invitations, waiting_invitations } from '@helpers/tribe_invitations'

/**
 * The chief's membership page keeps what it shows in its query string
 * (docs/tribes/membership-review.md): the tab, the pilot, the queue's filter
 * chip and the pilot's section. The server renders exactly that, so nothing
 * jumps after load, and a decision re-renders the same view in place.
 */
export const MEMBERSHIP_TABS = ['requests', 'members', 'audit'] as const
export type MembershipTab = typeof MEMBERSHIP_TABS[number]
export type MembershipPageQueue = 'requests' | 'members'

/** The Members filter that lists the group's invites. */
export const INVITED = 'invited'

/** A row of the queue: a membership, or an invite under the Invited filter. */
export interface QueueRow extends MembershipQueueRow {
    invitation?: TribeInvitation;
}

/**
 * An invite's id among the memberships of the queue (`m=` in the URL): below
 * zero, so it is never taken for a membership's.
 */
export const invite_row_id = (invitation_id: number) => -invitation_id

/** Invites as rows for the Members queue: the waiting ones, then the ones no longer waiting. */
export function invite_rows(invitations: TribeInvitation[]): QueueRow[] {
    return [...waiting_invitations(invitations), ...answered_invitations(invitations)].map((invitation) => ({
        membership_id: invite_row_id(invitation.id),
        user_id: invitation.user_id,
        character_id: invitation.character_id,
        character_name: invitation.character_name,
        corporation_ticker: null,
        since: invitation.created_at,
        days: null,
        state: INVITED,
        invitation,
    }))
}

/** Filter chips per queue, the first being the default. */
export const MEMBERSHIP_FILTERS: Record<MembershipPageQueue, readonly string[]> = {
    requests: ['all', 'qualified', 'unqualified'],
    members: ['active', INVITED, 'inactive', 'unqualified'],
}

/** The pilot's own tabs: Qualifications / Capabilities, Background / Activity, History. */
export const REVIEW_SECTIONS = ['qual', 'back', 'hist'] as const

export interface MembershipPageState {
    tab:        MembershipTab | null;
    m:          number | null;
    filter:     string | null;
    section:    string | null;
}

export interface MembershipPageView {
    tab:                MembershipTab;
    selected_request:   number | null;
    selected_member:    number | null;
    request_filter:     string;
    member_filter:      string;
    section:            string | null;
}

const one_of = <T extends string>(value: string | null, allowed: readonly T[]): T | null =>
    value !== null && (allowed as readonly string[]).includes(value) ? value as T : null

export function read_membership_state(params: URLSearchParams): MembershipPageState {
    const m = parseInt(params.get('m') ?? '')
    // Invitations was a tab of its own; older links still name it.
    const was_invitations = params.get('tab') === 'invitations'
    return {
        tab: was_invitations ? 'members' : one_of(params.get('tab'), MEMBERSHIP_TABS),
        m: Number.isFinite(m) ? m : null,
        filter: was_invitations ? INVITED : params.get('filter'),
        section: one_of(params.get('section'), REVIEW_SECTIONS),
    }
}

/** The members page with only the state that differs from its defaults. */
export function membership_page_href(page_url: string, state: Partial<MembershipPageState>): string {
    const params = new URLSearchParams()
    if (state.tab) params.set('tab', state.tab)
    if (state.m !== null && state.m !== undefined) params.set('m', String(state.m))
    if (state.filter) params.set('filter', state.filter)
    if (state.section && state.section !== REVIEW_SECTIONS[0]) params.set('section', state.section)
    const query = params.toString()
    return query ? `${page_url}?${query}` : page_url
}

const shows = (row: MembershipQueueRow, filter: string) => filter === 'all' || row.state === filter

/**
 * What the page opens on. The tab from the URL, else the pilot's tab, else
 * Requests when there are any. The pilot from the URL when they are in that
 * queue and its filter shows them, else the first pilot the filter shows.
 */
export function resolve_membership_view(
    state: MembershipPageState,
    requests: MembershipQueueRow[],
    members: MembershipQueueRow[],
): MembershipPageView {
    const in_requests = state.m !== null && requests.some((row) => row.membership_id === state.m)
    const in_members = state.m !== null && members.some((row) => row.membership_id === state.m)
    // With nobody but invited pilots, Requests stays the first thing to see.
    const has_members = members.some((row) => row.state !== INVITED)
    const tab: MembershipTab = state.tab
        ?? (in_requests ? 'requests' : in_members ? 'members' : requests.length > 0 || !has_members ? 'requests' : 'members')

    const filter_for = (view: MembershipPageQueue) =>
        tab === view ? one_of(state.filter, MEMBERSHIP_FILTERS[view]) ?? MEMBERSHIP_FILTERS[view][0] : MEMBERSHIP_FILTERS[view][0]
    const request_filter = filter_for('requests')
    const member_filter = filter_for('members')

    const pick = (rows: MembershipQueueRow[], filter: string, mine: boolean) => {
        const shown = rows.filter((row) => shows(row, filter))
        if (mine && shown.some((row) => row.membership_id === state.m)) return state.m
        return shown[0]?.membership_id ?? null
    }

    return {
        tab,
        selected_request: pick(requests, request_filter, tab === 'requests'),
        selected_member: pick(members, member_filter, tab === 'members'),
        request_filter,
        member_filter,
        section: tab === 'requests' || tab === 'members' ? state.section : null,
    }
}

/**
 * The pilot to open after a decision: the next one the filter shows below the
 * decided pilot in the queue as it was, else the one above. Null when the
 * queue the filter shows is now empty.
 */
export function next_pilot(before: MembershipQueueRow[], after: MembershipQueueRow[], decided: number, filter: string): number | null {
    const still = new Set(after.filter((row) => shows(row, filter)).map((row) => row.membership_id))
    const at = before.findIndex((row) => row.membership_id === decided)
    if (at < 0) return [...still][0] ?? null
    const below = before.slice(at + 1).find((row) => still.has(row.membership_id))
    const above = before.slice(0, at).reverse().find((row) => still.has(row.membership_id))
    return below?.membership_id ?? above?.membership_id ?? null
}

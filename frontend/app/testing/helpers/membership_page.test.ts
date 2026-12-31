import { describe, expect, it } from 'vitest'
import type { MembershipQueueRow } from '@dtypes/api.minmatar.org'
import {
    membership_page_href,
    next_pilot,
    read_membership_state,
    resolve_membership_view,
} from '@helpers/membership_page'

const row = (membership_id: number, state: string) => ({ membership_id, state }) as unknown as MembershipQueueRow
const requests = [row(1, 'unqualified'), row(2, 'qualified'), row(3, 'qualified')]
const members = [row(10, 'active'), row(11, 'inactive')]
const state = (query: string) => read_membership_state(new URLSearchParams(query))

describe('read_membership_state', () => {
    it('reads known values and drops the rest', () => {
        expect(state('tab=audit&m=7&filter=qualified&section=back')).toEqual({ tab: 'audit', m: 7, filter: 'qualified', section: 'back' })
        expect(state('tab=nope&m=x&section=zzz')).toEqual({ tab: null, m: null, filter: null, section: null })
    })
})

describe('membership_page_href', () => {
    it('keeps only what differs from the defaults', () => {
        expect(membership_page_href('/p/', {})).toBe('/p/')
        expect(membership_page_href('/p/', { tab: 'members', m: 10, filter: 'inactive', section: 'qual' })).toBe('/p/?tab=members&m=10&filter=inactive')
        expect(membership_page_href('/p/', { tab: 'requests', m: 0, section: 'hist' })).toBe('/p/?tab=requests&m=0&section=hist')
    })
})

describe('old links to the Invitations tab', () => {
    it('open the Invited filter of Members', () => {
        expect(state('tab=invitations')).toMatchObject({ tab: 'members', filter: 'invited' })
    })
})

describe('resolve_membership_view', () => {
    it('stays on Requests when there are only invited pilots', () => {
        expect(resolve_membership_view(state(''), [], [row(-5, 'invited')]).tab).toBe('requests')
        expect(resolve_membership_view(state('filter=invited&tab=members'), [], [row(-5, 'invited')])).toMatchObject({ tab: 'members', selected_member: -5 })
    })

    it('opens Requests and its first pilot by default', () => {
        const view = resolve_membership_view(state(''), requests, members)
        expect(view).toMatchObject({ tab: 'requests', selected_request: 1, selected_member: 10, request_filter: 'all', member_filter: 'active', section: null })
    })

    it('opens Members when there are no requests', () => {
        expect(resolve_membership_view(state(''), [], members).tab).toBe('members')
        expect(resolve_membership_view(state(''), [], []).tab).toBe('requests')
    })

    it('opens the tab of the pilot the URL names', () => {
        const view = resolve_membership_view(state('m=11&filter=inactive'), requests, members)
        expect(view).toMatchObject({ tab: 'members', selected_member: 11, member_filter: 'inactive' })
    })

    it('falls back to the first pilot the filter shows', () => {
        expect(resolve_membership_view(state('tab=requests&m=1&filter=qualified'), requests, members).selected_request).toBe(2)
        expect(resolve_membership_view(state('tab=requests&filter=bogus'), requests, members).request_filter).toBe('all')
        expect(resolve_membership_view(state('tab=members&filter=unqualified'), requests, members).selected_member).toBeNull()
    })

    it('keeps the section only on a queue tab', () => {
        expect(resolve_membership_view(state('tab=requests&section=back'), requests, members).section).toBe('back')
        expect(resolve_membership_view(state('tab=audit&section=back'), requests, members).section).toBeNull()
    })
})

describe('next_pilot', () => {
    it('opens the next pilot below, else above', () => {
        expect(next_pilot(requests, [requests[0], requests[2]], 2, 'all')).toBe(3)
        expect(next_pilot(requests, [requests[0], requests[1]], 3, 'all')).toBe(2)
    })

    it('skips pilots the filter hides and ends empty', () => {
        expect(next_pilot(requests, [requests[0], requests[2]], 2, 'qualified')).toBe(3)
        expect(next_pilot(requests, [requests[0]], 2, 'qualified')).toBeNull()
    })

    it('opens the first shown pilot when the decided one was not in the list', () => {
        expect(next_pilot([], [requests[1]], 9, 'all')).toBe(2)
    })
})

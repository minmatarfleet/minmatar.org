import { describe, expect, it } from 'vitest'

import type { TribeGroup, TribeMembership } from '@dtypes/api.minmatar.org'
import { tribe_group_apply_ui_state, tribe_group_chief_links, tribe_group_shows_invite, tribe_group_shows_membership_action } from '@helpers/tribe_group_apply_ui'

function group(overrides: Partial<TribeGroup> = {}): TribeGroup {
    return {
        id: 1,
        tribe_id: 1,
        tribe_name: 'Pulse',
        name: 'Fleet Commanders',
        code: 'pulse.fleet-commanders',
        description: '',
        member_count: 0,
        requirements: [],
        ...overrides,
    }
}

function membership(status: TribeMembership['status']): TribeMembership {
    return {
        id: 10,
        user_id: 5,
        tribe_group_id: 1,
        status,
        characters: [],
    }
}

describe('tribe_group_apply_ui_state', () => {
    it('shows apply for guests when not blocked by trial', () => {
        const state = tribe_group_apply_ui_state({
            group: group({ can_apply: true }),
            membership: null,
            is_auth: false,
            is_leader: false,
            user_on_trial: false,
        })

        expect(state.can_show_apply).toBe(true)
        expect(state.show_ineligible).toBe(false)
    })

    it('blocks apply for ineligible authenticated users with affiliation names', () => {
        const state = tribe_group_apply_ui_state({
            group: group({
                can_apply: false,
                allowed_affiliations: [{ id: 1, name: 'Alliance' }],
            }),
            membership: null,
            is_auth: true,
            is_leader: false,
            user_on_trial: false,
        })

        expect(state.can_show_apply).toBe(false)
        expect(state.show_ineligible).toBe(true)
        expect(state.affiliation_names).toBe('Alliance')
    })

    it('hides apply when trial is required and user is on trial', () => {
        const state = tribe_group_apply_ui_state({
            group: group({ can_apply: true, require_off_trial: true }),
            membership: null,
            is_auth: true,
            is_leader: false,
            user_on_trial: true,
        })

        expect(state.can_show_apply).toBe(false)
        expect(state.blocked_by_trial).toBe(true)
    })

    it.each([true, false])('offers nobody Apply in an invite-only group (signed in: %s)', (is_auth) => {
        const state = tribe_group_apply_ui_state({
            group: group({ can_apply: false, invite_only: true }),
            membership: null,
            is_auth,
            is_leader: false,
            user_on_trial: false,
        })

        expect(state.can_show_apply).toBe(false)
        expect(state.show_ineligible).toBe(false)
        expect(state.show_invite_only).toBe(true)
    })

    it('does not tell members or chiefs of an invite-only group to wait for an invite', () => {
        const args = { group: group({ invite_only: true }), is_auth: true, user_on_trial: false }
        expect(tribe_group_apply_ui_state({ ...args, membership: membership('active'), is_leader: false }).show_invite_only).toBe(false)
        expect(tribe_group_apply_ui_state({ ...args, membership: null, is_leader: true }).show_invite_only).toBe(false)
    })
})

describe('tribe_group_shows_membership_action', () => {
    const base = { is_auth: true, is_leader: false, can_apply: false, has_open_membership: false }

    it('shows Sign in to apply to a logged-out pilot', () => {
        expect(tribe_group_shows_membership_action({ ...base, is_auth: false })).toBe(true)
    })

    it('shows no Sign in to apply on an invite-only group, but keeps the membership button', () => {
        expect(tribe_group_shows_membership_action({ ...base, is_auth: false, invite_only: true })).toBe(false)
        expect(tribe_group_shows_membership_action({ ...base, has_open_membership: true, invite_only: true })).toBe(true)
    })

    it('shows Apply when the pilot can apply', () => {
        expect(tribe_group_shows_membership_action({ ...base, can_apply: true })).toBe(true)
    })

    it('shows Withdraw or Membership while a membership is open', () => {
        expect(tribe_group_shows_membership_action({ ...base, has_open_membership: true })).toBe(true)
    })

    it('never shows a chief their own Apply', () => {
        expect(tribe_group_shows_membership_action({ ...base, is_leader: true, can_apply: true })).toBe(false)
        expect(tribe_group_shows_membership_action({ ...base, is_leader: true, is_auth: false })).toBe(false)
    })

    it('shows nothing to a pilot who cannot apply and has no membership', () => {
        expect(tribe_group_shows_membership_action(base)).toBe(false)
    })
})

describe('tribe_group_chief_links', () => {
    const base = { can_manage: false, can_manage_structure: false, group_active: true, tribe_active: true }

    it('gives a pilot without rights no chief links', () => {
        expect(tribe_group_chief_links(base)).toEqual([])
    })

    it('gives a group manager only Manage membership', () => {
        expect(tribe_group_chief_links({ ...base, can_manage: true })).toEqual(['manage_membership'])
    })

    it('lets a structure manager rename and archive an active group', () => {
        expect(tribe_group_chief_links({ ...base, can_manage_structure: true })).toEqual(['rename', 'archive'])
    })

    it('offers restore for an archived group in an active tribe', () => {
        expect(tribe_group_chief_links({ ...base, can_manage_structure: true, group_active: false }))
            .toEqual(['rename', 'restore'])
    })

    it('offers no restore while the tribe is archived', () => {
        expect(tribe_group_chief_links({ ...base, can_manage_structure: true, group_active: false, tribe_active: false }))
            .toEqual(['rename'])
    })
})

describe('tribe_group_shows_invite', () => {
    const chief = { is_active: true, can_manage: true, is_leader: true, can_apply: false }

    it('shows for a chief, even where the API says they could apply', () => {
        expect(tribe_group_shows_invite(chief)).toBe(true)
        expect(tribe_group_shows_invite({ ...chief, can_apply: true })).toBe(true)
    })

    it('shows for another manager only when they have nothing to apply for', () => {
        expect(tribe_group_shows_invite({ ...chief, is_leader: false })).toBe(true)
        expect(tribe_group_shows_invite({ ...chief, is_leader: false, can_apply: true })).toBe(false)
    })

    it('never shows for a pilot who cannot manage the group, or on an archived group', () => {
        expect(tribe_group_shows_invite({ ...chief, can_manage: false, is_leader: false })).toBe(false)
        expect(tribe_group_shows_invite({ ...chief, is_active: false })).toBe(false)
    })
})

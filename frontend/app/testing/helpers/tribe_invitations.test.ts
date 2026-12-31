import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'

import type { TribeInvitation, TribeInvitationCandidate } from '@dtypes/api.minmatar.org'
import { i18n } from '@helpers/i18n'
import {
    answered_invitations,
    candidate_pick,
    candidate_reason,
    invitation_again_from,
    invitation_answer,
    invitation_days_left,
    invitation_dm_text,
    invitation_dm_undelivered,
    invitation_no_discord,
    open_invitation_for_group,
    sort_candidates,
    waiting_invitations,
} from '@helpers/tribe_invitations'
import { ui } from '@i18n/ui'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const { t } = i18n(new URL('https://my.minmatar.org/'))
const has_key = (key: string) => Object.prototype.hasOwnProperty.call(ui.en, key)

function invitation(overrides: Partial<TribeInvitation> = {}): TribeInvitation {
    return {
        id: 1,
        tribe_id: 1,
        tribe_name: 'Capitals',
        tribe_group_id: 1,
        tribe_group_name: 'Dreads',
        user_id: 2,
        character_id: 91002,
        character_name: 'Teysha Blackblade',
        corporation_id: null,
        corporation_name: null,
        invited_by_id: 3,
        invited_by_character_id: 91001,
        invited_by_name: 'Casper Sullivan',
        note: '',
        status: 'pending',
        created_at: '2026-10-23T19:12:00Z',
        expires_at: '2026-11-06T19:12:00Z',
        responded_at: null,
        joined_character_count: null,
        dm_status: 'sent',
        dm_error: '',
        ...overrides,
    }
}

function candidate(overrides: Partial<TribeInvitationCandidate> = {}): TribeInvitationCandidate {
    return {
        user_id: 5,
        character_id: 92004354,
        character_name: 'Naomi Skylar',
        corporation_id: null,
        corporation_name: null,
        matched_character_name: '',
        blocker: null,
        membership_id: null,
        blocker_date: null,
        ...overrides,
    }
}

const now = new Date('2026-10-30T12:00:00Z')

describe('the texts', () => {
    it('has one for every answer and blocker the API sends', () => {
        const answers = ['declined', 'withdrawn', 'expired'].map((status) => `tribes.invite.answer.${status}`)
        const blockers = ['member', 'applied', 'invited', 'declined_recently', 'on_trial', 'not_eligible'].map((blocker) => `tribes.invite.blocker.${blocker}`)
        expect([...answers, ...blockers].filter((key) => !has_key(key))).toEqual([])
    })
})

describe('the Discord DM', () => {
    it('says what became of it', () => {
        expect(invitation_dm_text(invitation(), t)).toBe('Delivered')
        expect(invitation_dm_text(invitation({ dm_status: 'pending' }), t)).toBe('On its way')
        expect(invitation_dm_text(invitation({ dm_status: 'failed' }), t)).toBe('Not delivered')
        expect(invitation_dm_text(invitation({ dm_status: null }), t)).toBe('Not sent: they muted invites')
    })

    it('counts as undelivered only while the invite waits', () => {
        const skipped = invitation({ dm_status: 'skipped', dm_error: 'No Discord link' })
        expect(invitation_dm_undelivered(skipped)).toBe(true)
        expect(invitation_no_discord(skipped)).toBe(true)
        expect(invitation_no_discord(invitation({ dm_error: 'Discord DM forbidden (403)' }))).toBe(false)
        expect(invitation_dm_undelivered({ ...skipped, status: 'accepted' })).toBe(false)
    })
})

describe('the time left', () => {
    it('counts the last day as one', () => {
        expect(invitation_days_left(invitation(), t, now)).toBe('8 days left')
        expect(invitation_days_left(invitation({ expires_at: '2026-10-30T13:00:00Z' }), t, now)).toBe('1 day left')
    })

    it('gives the day of the answer, or of the expiry', () => {
        expect(invitation_answer(invitation({ status: 'declined', responded_at: '2026-10-20T10:00:00Z' }), t, 'en')).toBe('Declined Tue 20 Oct')
        expect(invitation_answer(invitation({ status: 'expired' }), t, 'en')).toBe('Expired Fri 6 Nov')
    })

    it('says from when a pilot who declined can be invited again', () => {
        const declined = invitation({ status: 'declined', responded_at: '2026-10-20T10:00:00Z' })
        expect(invitation_again_from(declined, 'en', now)).toBe('Thu 19 Nov')
        expect(invitation_again_from(declined, 'en', new Date('2026-11-20T12:00:00Z'))).toBeNull()
        expect(invitation_again_from(invitation({ status: 'withdrawn', responded_at: '2026-10-20T10:00:00Z' }), 'en', now)).toBeNull()
    })
})

describe('the order of the invites', () => {
    const ids = (invitations: TribeInvitation[]) => invitations.map(({ id }) => id)
    const all = [
        invitation({ id: 1, expires_at: '2026-11-09T00:00:00Z' }),
        invitation({ id: 2, expires_at: '2026-11-05T00:00:00Z' }),
        invitation({ id: 3, expires_at: '2026-11-10T00:00:00Z', dm_status: 'skipped' }),
        invitation({ id: 4, status: 'declined', responded_at: '2026-10-20T00:00:00Z' }),
        invitation({ id: 5, status: 'withdrawn', responded_at: '2026-10-25T00:00:00Z' }),
        invitation({ id: 6, status: 'accepted', responded_at: '2026-10-26T00:00:00Z' }),
    ]

    it('puts an undelivered one first, then the one that expires soonest', () => {
        expect(ids(waiting_invitations(all))).toEqual([3, 2, 1])
    })

    it('lists the answered ones latest first, without the pilots who joined', () => {
        expect(ids(answered_invitations(all))).toEqual([5, 4])
    })
})

describe('the search', () => {
    it('says why a pilot can’t be invited', () => {
        expect(candidate_reason(candidate(), 'Dreads', t, 'en')).toBe('')
        expect(candidate_reason(candidate({ blocker: 'declined_recently', blocker_date: '2026-11-19T08:00:00Z' }), 'Dreads', t, 'en'))
            .toBe('Declined. Invite again from Thu 19 Nov')
        expect(candidate_reason(candidate({ blocker: 'not_eligible' }), 'Dreads', t, 'en')).toBe('Can’t apply to Dreads')
        // A group's own "$&" isn't a replacement pattern.
        expect(candidate_reason(candidate({ blocker: 'not_eligible' }), 'A$&B', t, 'en')).toBe('Can’t apply to A$&B')
    })

    it('puts who can be invited first, then who applied', () => {
        const found = [candidate({ user_id: 1, blocker: 'member' }), candidate({ user_id: 2, blocker: 'applied' }), candidate({ user_id: 3 }), candidate({ user_id: 4 })]
        expect(sort_candidates(found).map(({ user_id }) => user_id)).toEqual([3, 4, 2, 1])
    })

    it('picks a pilot without a corporation too', () => {
        expect(candidate_pick(candidate())).toMatchObject({ user_id: 5, name: 'Naomi Skylar', logo: '', corporation: '' })
        expect(candidate_pick(candidate({ corporation_id: 98000001, corporation_name: 'MegaCorp' }))).toMatchObject({ corporation: 'MegaCorp' })
    })
})

describe('open_invitation_for_group', () => {
    it('finds the waiting invite to this group only', () => {
        const invites = [
            invitation({ id: 1, tribe_group_id: 2 }),
            invitation({ id: 2, tribe_group_id: 1, status: 'declined' }),
            invitation({ id: 3, tribe_group_id: 1 }),
        ]
        expect(open_invitation_for_group(invites, 1)?.id).toBe(3)
        expect(open_invitation_for_group(invites, 9)).toBeNull()
    })
})

import { describe, expect, it } from 'vitest'
import { ui } from '@i18n/ui'
import type { CorporationDiscordInvitePerson } from '@dtypes/api.minmatar.org'
import {
    invite_error_key,
    invite_row_status,
    invite_status_key,
    list_age,
    parse_invite_form,
} from '@helpers/corporations/discord_invites'

const NOW = new Date('2026-12-20T12:00:00Z')
const DAY = 24 * 60 * 60 * 1000

function person(extra: Partial<CorporationDiscordInvitePerson> = {}): CorporationDiscordInvitePerson {
    return {
        user_id: 1,
        name: 'Alice',
        has_discord: true,
        on_server: false,
        switched_off: false,
        last_invited_at: null,
        last_status: null,
        can_resend_at: null,
        skip_reason: null,
        ...extra,
    }
}

function days_ago(days: number) {
    return new Date(NOW.getTime() - days * DAY).toISOString()
}

describe('parse_invite_form', () => {
    it('keeps each ticked pilot once and drops junk', () => {
        const form = new FormData()
        for (const value of ['3', '3', 'x', '-1', '5']) form.append('user_ids', value)
        form.set('action', 'send')
        form.set('note', '  hi  ')
        expect(parse_invite_form(form)).toEqual({ action: 'send', user_ids: [3, 5], note: 'hi' })
    })

    it('reads an unknown action as back, so nothing is sent', () => {
        const form = new FormData()
        form.set('action', 'delete_everything')
        expect(parse_invite_form(form).action).toBe('back')
    })
})

describe('invite_row_status', () => {
    it('never invited', () => {
        expect(invite_row_status(person(), NOW, 'en').key).toBe('corporations.discord_invites.row_never')
    })

    it('switched off wins over everything else', () => {
        const row = invite_row_status(person({ skip_reason: 'switched_off', last_invited_at: days_ago(2) }), NOW, 'en')
        expect(row.key).toBe('corporations.discord_invites.row_switched_off')
    })

    it('invited recently says when it can be re-sent', () => {
        const row = invite_row_status(person({
            skip_reason: 'invited_recently',
            last_invited_at: days_ago(2),
            can_resend_at: new Date(NOW.getTime() + 5 * DAY).toISOString(),
            last_status: 'delivered',
        }), NOW, 'en')
        expect(row.key).toBe('corporations.discord_invites.row_wait_delivered')
        expect(row.when).toBe('2 days ago')
        expect(row.after).toBe('in 5 days')
    })

    it('invited today and failed says both that it failed and when to re-send', () => {
        const row = invite_row_status(person({
            skip_reason: 'invited_recently',
            last_invited_at: days_ago(0),
            can_resend_at: new Date(NOW.getTime() + 7 * DAY).toISOString(),
            last_status: 'failed',
        }), NOW, 'en')
        expect(row.key).toBe('corporations.discord_invites.row_wait_failed')
        expect(row.after).toBe('in 7 days')
    })

    it('a recent invite says what happened to it, whatever that was', () => {
        const recent = (last_status: string) => invite_row_status(person({
            skip_reason: 'invited_recently', last_invited_at: days_ago(1), last_status,
        }), NOW, 'en').key
        expect(recent('skipped')).toBe('corporations.discord_invites.row_wait_skipped')
        expect(recent('delivered')).toBe('corporations.discord_invites.row_wait_delivered')
        expect(recent('waiting')).toBe('corporations.discord_invites.row_wait_waiting')
        expect(recent('sending')).toBe('corporations.discord_invites.row_wait_waiting')
    })

    it('an older invite says what happened to it', () => {
        expect(invite_row_status(person({ last_invited_at: days_ago(12), last_status: 'delivered' }), NOW, 'en').key)
            .toBe('corporations.discord_invites.row_delivered')
        expect(invite_row_status(person({ last_invited_at: days_ago(9), last_status: 'failed' }), NOW, 'en').key)
            .toBe('corporations.discord_invites.row_failed')
        expect(invite_row_status(person({ last_invited_at: days_ago(9), last_status: 'skipped' }), NOW, 'en').key)
            .toBe('corporations.discord_invites.row_skipped')
    })
})

describe('copy', () => {
    it('every error and status has a string', () => {
        for (const code of ['nobody_picked', 'too_many', 'note_too_long', 'note_mentions', 'unavailable', 'not_connected', 'other'])
            expect(ui.en[invite_error_key(code)]).toBeTruthy()
        for (const status of ['waiting', 'sending', 'delivered', 'failed', 'skipped', 'joined', null])
            expect(ui.en[invite_status_key(status)]).toBeTruthy()
    })
})

describe('break it: parse_invite_form', () => {
    it('drops zero, decimals, exponents and empty values', () => {
        const form = new FormData()
        for (const value of ['0', '1.5', '1e3', '', ' ', 'NaN', '7']) form.append('user_ids', value)
        form.set('action', 'send')
        expect(parse_invite_form(form).user_ids).toEqual([7])
    })

    it('a missing action reads as back, and a missing note as empty', () => {
        const parsed = parse_invite_form(new FormData())
        expect(parsed.action).toBe('back')
        expect(parsed.note).toBe('')
        expect(parsed.user_ids).toEqual([])
    })

    it('a whitespace-only note becomes empty', () => {
        const form = new FormData()
        form.set('action', 'send')
        form.set('note', ' \n\t ')
        expect(parse_invite_form(form).note).toBe('')
    })

    it('does not cut a long note itself: the server decides', () => {
        const form = new FormData()
        form.set('action', 'send')
        form.set('note', 'x'.repeat(301))
        expect(parse_invite_form(form).note.length).toBe(301)
    })

    it('ignores a file in the user_ids field', () => {
        const form = new FormData()
        form.append('user_ids', new File(['9'], 'a.txt'))
        form.append('user_ids', '4')
        expect(parse_invite_form(form).user_ids).toEqual([4])
    })

    it('only send, review, refresh and back are actions', () => {
        for (const action of ['send', 'review', 'refresh', 'back']) {
            const form = new FormData()
            form.set('action', action)
            expect(parse_invite_form(form).action).toBe(action)
        }
        const form = new FormData()
        form.set('action', 'SEND')
        expect(parse_invite_form(form).action).toBe('back')
    })
})

describe('break it: invite_row_status', () => {
    it('invited recently with no can_resend_at does not throw', () => {
        expect(() => invite_row_status(person({
            skip_reason: 'invited_recently', last_invited_at: days_ago(1), can_resend_at: null,
        }), NOW, 'en')).not.toThrow()
    })

    it('an invite exactly 7 days old is not "recently"', () => {
        const row = invite_row_status(person({ last_invited_at: days_ago(7), last_status: 'delivered' }), NOW, 'en')
        expect(row.key).not.toContain('row_wait')
    })

    it('every status of an old invite has a string key', () => {
        for (const status of ['waiting', 'sending', 'delivered', 'failed', 'skipped', 'joined', null]) {
            const row = invite_row_status(person({ last_invited_at: days_ago(9), last_status: status }), NOW, 'en')
            expect(ui.en[row.key as keyof typeof ui.en]).toBeTruthy()
        }
    })

    it('an unknown status still renders something', () => {
        const row = invite_row_status(person({ last_invited_at: days_ago(9), last_status: 'bogus' }), NOW, 'en')
        expect(ui.en[row.key as keyof typeof ui.en]).toBeTruthy()
    })

    it('a last_invited_at in the future does not throw', () => {
        expect(() => invite_row_status(person({ last_invited_at: days_ago(-2), last_status: 'delivered' }), NOW, 'en')).not.toThrow()
    })
})

describe('break it: error codes', () => {
    it('an unknown code falls back to the other message', () => {
        expect(invite_error_key('something_new')).toBe(invite_error_key('other'))
        expect(invite_error_key('')).toBe(invite_error_key('other'))
    })

    it('an unknown status falls back to a string', () => {
        expect(ui.en[invite_status_key('bogus' as never)]).toBeTruthy()
    })
})

describe('list_age', () => {
    it('says minutes under an hour, then hours', () => {
        expect(list_age('2026-12-20T11:48:00Z', NOW, 'en')).toBe('12 minutes ago')
        expect(list_age('2026-12-20T10:00:00Z', NOW, 'en')).toBe('2 hours ago')
    })
    it('is empty when the list was never read, and never says the future', () => {
        expect(list_age(null, NOW, 'en')).toBe('')
        expect(list_age('2026-12-20T12:30:00Z', NOW, 'en')).toBe('this minute')
    })
})

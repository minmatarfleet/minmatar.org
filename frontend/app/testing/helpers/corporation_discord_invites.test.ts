import { describe, expect, it } from 'vitest'
import { ui } from '@i18n/ui'
import type { CorporationDiscordInvitePerson } from '@dtypes/api.minmatar.org'
import {
    invite_error_key,
    invite_row_status,
    invite_status_key,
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
        expect(row.key).toBe('corporations.discord_invites.row_wait')
        expect(row.when).toBe('2 days ago')
        expect(row.after).toBe('in 5 days')
    })

    it('an older invite says what happened to it', () => {
        expect(invite_row_status(person({ last_invited_at: days_ago(12), last_status: 'delivered' }), NOW, 'en').key)
            .toBe('corporations.discord_invites.row_delivered')
        expect(invite_row_status(person({ last_invited_at: days_ago(9), last_status: 'failed' }), NOW, 'en').key)
            .toBe('corporations.discord_invites.row_failed')
    })
})

describe('copy', () => {
    it('every error and status has a string', () => {
        for (const code of ['nobody_picked', 'too_many', 'note_too_long', 'note_mentions', 'unavailable', 'not_connected', 'other'])
            expect(ui.en[invite_error_key(code)]).toBeTruthy()
        for (const status of ['waiting', 'sending', 'delivered', 'failed', 'joined', null])
            expect(ui.en[invite_status_key(status)]).toBeTruthy()
    })
})

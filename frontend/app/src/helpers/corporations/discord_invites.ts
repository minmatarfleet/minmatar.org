import type { CorporationDiscordInvitePerson } from '@dtypes/api.minmatar.org'
import type { ui } from '@i18n/ui'

// Settings › Discord server › Invite missing members (#3639).

export type UiKey = keyof typeof ui['en']

export type InviteAction = 'review' | 'send' | 'back' | 'refresh'

const ACTIONS: InviteAction[] = ['review', 'send', 'back', 'refresh']

const DAY = 24 * 60 * 60 * 1000

/** The posted form: what to do, who is ticked, and the note. */
export function parse_invite_form(form: FormData) {
    const action = String(form.get('action') ?? '')
    const user_ids = [...new Set(
        form.getAll('user_ids')
            .map((value) => String(value).trim())
            .filter((value) => /^[1-9][0-9]*$/.test(value))
            .map((value) => Number(value)),
    )]
    return {
        action: (ACTIONS as string[]).includes(action) ? action as InviteAction : 'back',
        user_ids,
        note: String(form.get('note') ?? '').trim(),
    }
}

const ERRORS: Record<string, UiKey> = {
    nobody_picked: 'corporations.discord_invites.error_nobody',
    too_many: 'corporations.discord_invites.error_too_many',
    note_too_long: 'corporations.discord_invites.error_note_long',
    note_mentions: 'corporations.discord_invites.error_note_mentions',
    unavailable: 'corporations.discord_invites.error_unavailable',
    not_connected: 'corporations.discord_invites.error_not_connected',
}

/** What the page says for a send the server refused. */
export function invite_error_key(code: string): UiKey {
    return ERRORS[code] ?? 'corporations.discord_invites.error_unknown'
}

const STATUSES: Record<string, UiKey> = {
    waiting: 'corporations.discord_invites.status_waiting',
    sending: 'corporations.discord_invites.status_sending',
    delivered: 'corporations.discord_invites.status_delivered',
    failed: 'corporations.discord_invites.status_failed',
    skipped: 'corporations.discord_invites.status_skipped',
    joined: 'corporations.discord_invites.status_joined',
}

export function invite_status_key(status: string | null | undefined): UiKey {
    return STATUSES[status ?? ''] ?? STATUSES.waiting
}

// What became of an invite that can't be re-sent yet.
const WAITING_ROWS: Record<string, UiKey> = {
    waiting: 'corporations.discord_invites.row_wait_waiting',
    sending: 'corporations.discord_invites.row_wait_waiting',
    delivered: 'corporations.discord_invites.row_wait_delivered',
    failed: 'corporations.discord_invites.row_wait_failed',
    skipped: 'corporations.discord_invites.row_wait_skipped',
}

/** Whole days between two times, rounded the way people say them. */
function relative_days(from: Date, to: Date, lang: string) {
    const days = Math.round((to.getTime() - from.getTime()) / DAY)
    return new Intl.RelativeTimeFormat(lang, { numeric: 'auto' }).format(days, 'day')
}

/**
 * A row's status line: never invited, switched off, invited and when you
 * can re-send, or invited and what happened. `when` and `after` fill the
 * {when} and {after} placeholders.
 */
export function invite_row_status(person: CorporationDiscordInvitePerson, now: Date, lang: string) {
    const invited = person.last_invited_at ? new Date(person.last_invited_at) : null
    const when = invited ? relative_days(now, invited, lang) : ''
    const resend = person.can_resend_at ? new Date(person.can_resend_at) : null
    const after = resend ? relative_days(now, resend, lang) : ''
    let key: UiKey
    if (person.skip_reason === 'switched_off') key = 'corporations.discord_invites.row_switched_off'
    else if (!invited) key = 'corporations.discord_invites.row_never'
    else if (person.skip_reason === 'invited_recently') key = WAITING_ROWS[person.last_status ?? ''] ?? 'corporations.discord_invites.row_wait'
    else if (person.last_status === 'failed') key = 'corporations.discord_invites.row_failed'
    else if (person.last_status === 'skipped') key = 'corporations.discord_invites.row_skipped'
    else if (person.last_status === 'delivered') key = 'corporations.discord_invites.row_delivered'
    else key = 'corporations.discord_invites.row_sent'
    return { key, when, after }
}

/** How long ago the server's member list was read: "12 minutes ago". Empty when it never was. */
export function list_age(read_at: string | null | undefined, now: Date, lang: string) {
    if (!read_at) return ''
    const minutes = Math.min(0, Math.round((new Date(read_at).getTime() - now.getTime()) / 60000))
    const format = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' })
    if (minutes > -60) return format.format(minutes, 'minute')
    return format.format(Math.round(minutes / 60), 'hour')
}

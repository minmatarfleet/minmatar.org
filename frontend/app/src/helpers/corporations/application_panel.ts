import type { MyCorporationApplication } from '@dtypes/api.minmatar.org'

const MINUTE_MS = 60_000
const DAY_MS = 24 * 60 * MINUTE_MS

/** Discord opens the chat a moment after the application is sent: this long, the page looks for it again. */
const CHAT_WAIT_MINUTES = 3

/** Whole days since a date; 0 on the first day. */
export function days_since(date: string | null | undefined, now = new Date()): number {
    if (!date) return 0
    return Math.max(0, Math.floor((now.getTime() - new Date(date).getTime()) / DAY_MS))
}

/** A number of days to show: rounded, and at least 1. Null when it isn't known. */
export function shown_days(days: number | null | undefined): number | null {
    return days === null || days === undefined ? null : Math.max(1, Math.round(days))
}

/** The recruiters were reminded, and it has been longer than an answer usually takes. */
export function takes_longer(
    application: Pick<MyCorporationApplication, 'sent_at' | 'reminded_at'>,
    acceptance_days: number | null | undefined,
    now = new Date(),
): boolean {
    return Boolean(application.reminded_at)
        && days_since(application.sent_at, now) > (shown_days(acceptance_days) ?? 1)
}

/** Sent a moment ago and without its chat yet. */
export function waits_for_chat(
    application: Pick<MyCorporationApplication, 'sent_at' | 'discord_thread_url'>,
    now = new Date(),
): boolean {
    return !application.discord_thread_url
        && Boolean(application.sent_at)
        && now.getTime() - new Date(application.sent_at as string).getTime() < CHAT_WAIT_MINUTES * MINUTE_MS
}

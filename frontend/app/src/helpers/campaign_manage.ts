/** Shared by the campaign Settings tab, the new-campaign form and the payout codes screen. */
import type { CampaignChoice } from '@helpers/api.minmatar.org/campaigns'

/** The backend label for a stored value; the value itself when the label is unknown. */
export function choice_label(choices: CampaignChoice[] | undefined, value: string | null | undefined): string {
    if (!value) return ''
    return choices?.find((choice) => choice.value === value)?.label ?? value
}

/** The page slug a name gives: "Huola Push!" -> "huola-push". */
export function slug_from_name(name: string): string {
    return name
        .normalize('NFKD')
        .replace(/[̀-ͯ]/g, '')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '')
        .slice(0, 64)
        .replace(/-+$/g, '')
}

/** Whole weeks when it divides evenly, else days; '' when the end is not after the start. */
export function duration_parts(start_iso: string, end_iso: string): { value: number, unit: 'weeks' | 'days' | 'hours' } | null {
    const start = new Date(start_iso).getTime()
    const end = new Date(end_iso).getTime()
    if (Number.isNaN(start) || Number.isNaN(end) || end <= start) return null
    const hours = Math.round((end - start) / 3_600_000)
    if (hours < 48) return { value: hours, unit: 'hours' }
    const days = Math.round(hours / 24)
    if (days % 7 === 0) return { value: days / 7, unit: 'weeks' }
    return { value: days, unit: 'days' }
}

/** "3 Nov 19:25" in EVE time; "3 Nov 2026 19:25" with `with_year`. */
export function eve_date_time(lang: string, iso: string, with_year = false): string {
    const date = new Date(iso)
    if (Number.isNaN(date.getTime())) return ''
    const day = date.toLocaleDateString(lang, {
        day: 'numeric',
        month: 'short',
        ...(with_year ? { year: 'numeric' } : {}),
        timeZone: 'UTC',
    })
    return `${day} ${date.toISOString().slice(11, 16)}`
}

/** How far in the past a structure timer may be: the API refuses older ones. */
export const TIMER_PAST_GRACE_MS = 3_600_000

/** A timer more than an hour gone is a typo (wrong day or year), not a live timer. */
export function timer_in_past(iso: string, now: number = Date.now()): boolean {
    const when = Date.parse(iso)
    return !Number.isNaN(when) && when < now - TIMER_PAST_GRACE_MS
}

/** What the new-campaign form posted, to fill it again after a refusal. */
export type CampaignNewValues = {
    name:       string;
    slug:       string;
    kind:       string;
    start_at:   string;
    end_at:     string;
    systems:    { id: string, name: string }[];
}

export type CampaignNewErrors = {
    form?:      string;
    slug?:      string;
    systems?:   string;
    /** Shown under the start and end fields. */
    dates?:     string;
}

/** Which field of the new-campaign form a backend refusal is about. */
export function campaign_new_error_field(message: string): keyof CampaignNewErrors {
    if (/warzone/i.test(message)) return 'systems'
    if (/slug/i.test(message)) return 'slug'
    if (/\bend(_at)? must be after/i.test(message)) return 'dates'
    return 'form'
}


/** The backend's reason without the client's "Error changing campaign: " prefix. */
export function refusal_text(error: unknown, fallback: string): string {
    const message = error instanceof Error && error.message ? error.message : fallback
    return message.replace(/^Error [^:]{1,60}: /, '')
}

/**
 * The channels the campaign bot posts to, in the order the forms show them.
 * Each is `<slot>_channel_id` on the coordination server and on a linked
 * server (backend `campaigns/services/discord_posts.py`).
 */
export const DISCORD_CHANNEL_SLOTS = ['intel', 'timers', 'schedule', 'fleets'] as const
export type DiscordChannelSlot = typeof DISCORD_CHANNEL_SLOTS[number]

export function discord_channel_label_key<S extends DiscordChannelSlot>(slot: S): `campaigns.manage.coordination_${S}` {
    return `campaigns.manage.coordination_${slot}`
}

/** `{ intel_channel_id, timers_channel_id, ... }` from a value per slot. */
export function discord_channel_body(value: (slot: DiscordChannelSlot) => string): Record<`${DiscordChannelSlot}_channel_id`, string | null> {
    return Object.fromEntries(
        DISCORD_CHANNEL_SLOTS.map((slot) => [`${slot}_channel_id`, value(slot) || null])
    ) as Record<`${DiscordChannelSlot}_channel_id`, string | null>
}

import type { TagColors } from '@dtypes/layout_components'

/** The tag colour for a media submission's status (backend SubmissionStatus). */
export function media_status_color(status: string): TagColors {
    if (status === 'published') return 'green'
    if (['failed_check', 'denied', 'failed', 'discarded'].includes(status)) return 'fleet-red'
    if (['private', 'drafted'].includes(status)) return 'fleet-yellow'
    return 'alliance-blue'
}

/** Tags typed one per line or comma-separated, without blanks or a leading #. */
export function parse_tags(text: string): string[] {
    return text.split(/[\n,]/).map((tag) => tag.trim().replace(/^#/, '')).filter(Boolean)
}

/** The ui.ts key for a submission that is publishing: each kind goes to its own platform. */
export function publishing_label_key(kind: string) {
    if (kind === 'clip') return 'media.approvals.uploading_tiktok'
    if (kind === 'video') return 'media.approvals.publishing'
    if (kind === 'screenshots' || kind === 'reel') return 'media.approvals.posting_instagram'
    return 'media.approvals.publishing_other'
}

/** The channel a submission kind goes to, as the schedule names it. */
export function kind_platform(kind: string): string {
    if (kind === 'video') return 'youtube'
    if (kind === 'clip') return 'tiktok'
    return 'instagram'
}

/** A time as an EVE date and clock (UTC), e.g. 2026-12-19T13:00; blank when there is none. */
export function eve_input_value(when: string | Date | null | undefined): string {
    if (!when) return ''
    const date = new Date(when)
    return Number.isNaN(date.getTime()) ? '' : date.toISOString().slice(0, 16)
}

/** What EveTimeInput posts (2026-12-19T13:00:00Z), as ISO 8601; null when blank or not a time. */
export function parse_eve_input(value: string | null | undefined): string | null {
    const text = (value ?? '').trim()
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/.test(text)) return null
    const date = new Date(text)
    return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

/** The Monday `weeks` weeks from the one `day` falls in, as YYYY-MM-DD (EVE time). */
export function week_of(day: string | Date, weeks = 0): string {
    const date = new Date(typeof day === 'string' ? `${day.slice(0, 10)}T00:00:00Z` : day)
    const monday = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate()))
    monday.setUTCDate(monday.getUTCDate() - ((monday.getUTCDay() + 6) % 7) + 7 * weeks)
    return monday.toISOString().slice(0, 10)
}

export interface StoryApprovalChannel {
    id: number
    include: boolean
    scheduled_for: string | null
    title: string
    description: string
    tags: string[]
    caption: string
    tiktok_privacy: string
    tiktok_comment: boolean
    tiktok_duet: boolean
    tiktok_stitch: boolean
    tiktok_brand_organic: boolean
    tiktok_brand_content: boolean
}

export interface StoryApproval {
    channels: StoryApprovalChannel[]
    discord: { include: boolean, text: string, scheduled_for: string | null }
    private_first: boolean
}

/** The approve form's fields as the API's body: `channel` repeats each
 * channel's id; its fields are suffixed `-<id>`. A switch that is off sends
 * nothing, so its absence means left out. */
export function story_approval(form: { get(name: string): unknown, getAll(name: string): unknown[] }): StoryApproval {
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const ids = form.getAll('channel').map((id) => parseInt(String(id))).filter((id) => id > 0)
    return {
        channels: ids.map((id) => ({
            id,
            include: form.get(`include-${id}`) !== null,
            scheduled_for: parse_eve_input(text(`at-${id}`)),
            title: text(`title-${id}`),
            description: text(`description-${id}`),
            tags: parse_tags(text(`tags-${id}`)),
            caption: text(`caption-${id}`),
            tiktok_privacy: text(`tt-privacy-${id}`),
            tiktok_comment: form.get(`tt-comment-${id}`) !== null,
            tiktok_duet: form.get(`tt-duet-${id}`) !== null,
            tiktok_stitch: form.get(`tt-stitch-${id}`) !== null,
            tiktok_brand_organic: form.get(`tt-disclose-${id}`) !== null && form.get(`tt-brand-organic-${id}`) !== null,
            tiktok_brand_content: form.get(`tt-disclose-${id}`) !== null && form.get(`tt-brand-content-${id}`) !== null,
        })),
        discord: {
            include: form.get('include-discord') !== null,
            text: text('discord_text'),
            scheduled_for: parse_eve_input(text('at-discord')),
        },
        private_first: form.get('private_first') !== null,
    }
}

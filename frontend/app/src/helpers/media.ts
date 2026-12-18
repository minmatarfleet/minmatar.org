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
export function publishing_label_key(kind: string): 'media.approvals.uploading_tiktok' | 'media.approvals.publishing' | 'media.approvals.posting_instagram' {
    if (kind === 'clip') return 'media.approvals.uploading_tiktok'
    if (kind === 'video') return 'media.approvals.publishing'
    return 'media.approvals.posting_instagram'
}

/**
 * Why a reviewer denied a corporation application (#3539). Reviewers only:
 * the API never returns it to the applicant, and the Discord notice in the
 * applicant's thread doesn't carry it.
 */

/** The API's codes, in the order the Deny dialog lists them. */
export const APPLICATION_REJECTION_REASONS = [
    'no_reply',
    'requirements',
    'not_a_fit',
    'other_corp',
    'security',
    'other',
] as const

export type ApplicationRejectionReason = typeof APPLICATION_REJECTION_REASONS[number]

/** Matches EveCorporationApplication.REJECTION_NOTE_MAX_LENGTH. */
export const APPLICATION_REJECTION_NOTE_MAX_LENGTH = 500

export interface ApplicationRejection {
    reason: ApplicationRejectionReason;
    note: string;
}

export function is_application_rejection_reason(value: unknown): value is ApplicationRejectionReason {
    return typeof value === 'string'
        && (APPLICATION_REJECTION_REASONS as readonly string[]).includes(value)
}

/**
 * The reason and note the Deny dialog posted (its `data` field, JSON), or
 * null when no known reason was picked: the dialog's button stays disabled
 * until one is, so null means a tampered or stale request.
 */
export function application_rejection_from_form(raw: FormDataEntryValue | null | undefined): ApplicationRejection | null {
    if (typeof raw !== 'string' || !raw)
        return null
    let parsed: unknown
    try {
        parsed = JSON.parse(raw)
    } catch {
        return null
    }
    const reason = (parsed as { reason?: unknown })?.reason
    if (!is_application_rejection_reason(reason))
        return null
    const note = (parsed as { note?: unknown })?.note
    return {
        reason,
        note: typeof note === 'string'
            ? note.trim().slice(0, APPLICATION_REJECTION_NOTE_MAX_LENGTH)
            : '',
    }
}

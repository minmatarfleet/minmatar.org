import { useTranslations } from '@i18n/utils'
import { defaultLang } from '@i18n/ui'
import { t_key } from '@helpers/i18n'

/**
 * Turns the backend's feature 403 (`{detail: 'feature_denied', feature,
 * reason}`, see `feature_denial_reason` in groups/helpers/feature_access.py)
 * into a sentence that tells the pilot why and what to do.
 */

export const FEATURE_DENIED = 'feature_denied'

export const FEATURE_DENIAL_REASONS = [
    'on_leave',
    'alumni',
    'account_inactive',
    'affiliation',
    'not_eligible',
] as const

export type FeatureDenialReason = typeof FEATURE_DENIAL_REASONS[number]

/** Reasons that come from the pilot's status, not their role: these win over a screen's own refusal text. */
export const STATUS_DENIAL_REASONS = ['on_leave', 'alumni', 'account_inactive'] as const satisfies readonly FeatureDenialReason[]

const t = useTranslations(defaultLang)

function known_reason(reason:unknown):FeatureDenialReason {
    return FEATURE_DENIAL_REASONS.includes(reason as FeatureDenialReason)
        ? reason as FeatureDenialReason
        : 'not_eligible'
}

/** The message for a denial reason; unknown or missing reasons get the generic one. */
export function feature_denied_message(reason:unknown):string {
    return t(t_key('feature_denied.', known_reason(reason)))
}

/** The message for a parsed error body, or null when it isn't a feature denial. */
export function feature_denied_body_message(body:unknown):string | null {
    if (!body || typeof body !== 'object')
        return null
    const { detail, reason } = body as { detail?: unknown, reason?: unknown }
    return detail === FEATURE_DENIED ? feature_denied_message(reason) : null
}

/** reason → sentence for the status reasons, for client-side code that reads the 403 body itself. */
export function status_denied_messages():Record<string, string> {
    return Object.fromEntries(STATUS_DENIAL_REASONS.map((reason) => [reason, feature_denied_message(reason)]))
}

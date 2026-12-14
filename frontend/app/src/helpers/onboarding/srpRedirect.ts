import {
    get_onboarding_status,
    SRP_ONBOARDING_PROGRAM_TYPE,
} from '@helpers/api.minmatar.org/onboarding'
import { local_path } from '@helpers/local_path'

/** Where onboarding sends the pilot back to: a path on this site with no `..`, or `fallback`. */
export function safe_onboarding_return_path(raw: string | null, fallback: string): string {
    const trimmed = raw?.trim() ?? ''
    if (trimmed.includes('..')) return fallback
    return local_path(trimmed, fallback)
}

/** Non-superuser accounts with `srp.change_evefleetshipreimbursement` only (matches backend gate). */
export async function should_redirect_to_srp_onboarding(
    auth_token: string,
    has_explicit_srp_change_permission: boolean,
): Promise<boolean> {
    if (has_explicit_srp_change_permission) return false
    const st = await get_onboarding_status(auth_token, SRP_ONBOARDING_PROGRAM_TYPE)
    return !st.is_current
}

export async function is_onboarding_required(auth_token: string): Promise<boolean> {
    const st = await get_onboarding_status(auth_token, SRP_ONBOARDING_PROGRAM_TYPE)
    return !st.is_current
}

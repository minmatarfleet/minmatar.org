import type { SummaryCharacter } from '@dtypes/api.minmatar.org'

/** Set for a day when the pilot closes the token-fix dialog: no dialog, and no fetch, until it expires. */
export const TOKEN_FIX_SNOOZE_COOKIE = 'token_fix_snoozed'
/** Set for an hour when the pilot had nothing to fix, so the next pages don't fetch again. */
export const TOKEN_FIX_OK_COOKIE = 'token_fix_ok'
/** On the URL a Fix comes back to: open the dialog whatever the cookies say. */
export const TOKEN_FIX_PARAM = 'token_fix'

/**
 * The characters a pilot has to log in to EVE with again: the token EVE stopped
 * (`SUSPENDED`), or a working token that lacks scopes added since
 * (`SCOPES_OUTDATED`). The main comes first, then expired before outdated, then by name.
 */
export function characters_to_fix(characters: SummaryCharacter[]): SummaryCharacter[] {
    const expired = (pilot: SummaryCharacter) => pilot.token_status === 'SUSPENDED'
    return characters
        .filter((pilot) => expired(pilot) || (pilot.flags ?? []).includes('SCOPES_OUTDATED'))
        .sort((a, b) =>
            Number(b.is_primary === true) - Number(a.is_primary === true)
            || Number(expired(b)) - Number(expired(a))
            || a.character_name.localeCompare(b.character_name))
}

/**
 * Whether a page loads the token-fix check: a signed-in pilot, and either a Fix
 * just came back (`?token_fix=`) or neither cookie says to skip it.
 */
export function should_check_tokens(
    signed_in: boolean,
    search_params: URLSearchParams,
    has_cookie: (name: string) => boolean,
): boolean {
    if (!signed_in) return false
    if (search_params.has(TOKEN_FIX_PARAM)) return true
    return !has_cookie(TOKEN_FIX_SNOOZE_COOKIE) && !has_cookie(TOKEN_FIX_OK_COOKIE)
}

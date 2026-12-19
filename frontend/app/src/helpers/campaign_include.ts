/**
 * "Add to campaign" sends a character through the ESI sign-in and comes back to the campaign page with
 * `?include=<character_id>`. A link alone must not change anything (another site could send a pilot there),
 * so the click that starts the trip also leaves this short-lived cookie, and the page acts only when the
 * cookie names the same character.
 */
export const CAMPAIGN_INCLUDE_COOKIE = 'campaign_include'

const ONE_HOUR_IN_SECONDS = 60 * 60

/** The Alpine click expression that records which character the pilot chose to include. */
export function remember_include_script(character_id: number): string {
    return `document.cookie = '${CAMPAIGN_INCLUDE_COOKIE}=${Math.trunc(character_id)}; path=/; max-age=${ONE_HOUR_IN_SECONDS}; SameSite=Lax'`
}

/** True when the cookie records this pilot's own choice of this character. */
export function include_was_chosen(cookie_value: string | undefined, character_id: number): boolean {
    return Number.isInteger(character_id) && character_id > 0 && cookie_value === String(character_id)
}

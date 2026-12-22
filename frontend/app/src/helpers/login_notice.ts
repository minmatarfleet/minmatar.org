/**
 * The sign-in notice (`DiscordLoginNotice`) is shown once per browser: accepting
 * it stores this value, and `/redirects/auth_init` skips the notice only while
 * the stored value matches.
 *
 * The value is the date of the Terms of Service the pilot accepted
 * (`src/markdown/legal/terms.md`, "Last updated"). Set it to the new date when
 * the terms change, so every pilot accepts the new version at their next
 * sign-in (`testing/pages/legal_document.test.ts` keeps the two the same).
 */
export const LOGIN_NOTICE_STORAGE_KEY = 'discord_login_notice_accepted'
export const LOGIN_NOTICE_ACCEPTED_VALUE = '2026-12-22'

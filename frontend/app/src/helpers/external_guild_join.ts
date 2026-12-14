/**
 * Results of joining a tribe group's own Discord server (TribeExternalGuild).
 *
 * The join link (`/redirects/external_guild_join`) and the Discord OAuth
 * callback send the pilot back to the group page with `?external_guild=<code>`
 * (plus `id=<error id>` for some failures). The group page and the tribes
 * index turn that code into an alert so the pilot sees what happened.
 */
import type { TranslationKey } from '@helpers/i18n'
import { local_path } from '@helpers/local_path'

export const EXTERNAL_GUILD_PARAM = 'external_guild'

const ERROR_ID = /^[A-Za-z0-9_-]{1,64}$/

interface ResultKeys {
    title:      TranslationKey;
    content:    TranslationKey;
}

const FAILED: ResultKeys = {
    title: 'external_guild.failed.title',
    content: 'external_guild.failed.content',
}

/** Every code the backend sends (join endpoint and OAuth callback), and the message for it. */
export const EXTERNAL_GUILD_RESULTS: Record<string, ResultKeys> = {
    joined: { title: 'external_guild.joined.title', content: 'external_guild.joined.content' },
    no_seat: { title: 'external_guild.no_seat.title', content: 'external_guild.no_seat.content' },
    seat_status: { title: 'external_guild.seat_status.title', content: 'external_guild.seat_status.content' },
    no_binding: { title: 'external_guild.no_binding.title', content: 'external_guild.no_binding.content' },
    expired: { title: 'external_guild.expired.title', content: 'external_guild.expired.content' },
    denied: { title: 'external_guild.denied.title', content: 'external_guild.denied.content' },
    discord_mismatch: { title: 'external_guild.discord_mismatch.title', content: 'external_guild.discord_mismatch.content' },
    misconfigured: FAILED,
    exchange_failed: FAILED,
    no_user: FAILED,
    join_failed: FAILED,
}

export interface ExternalGuildResult extends ResultKeys {
    /** Error id to quote in #help, when the backend sent one. */
    error_id:   string | null;
}

/** The result in a URL's query, or null when there is none (or it is unknown). */
export function external_guild_result(params:URLSearchParams):ExternalGuildResult | null {
    const code = params.get(EXTERNAL_GUILD_PARAM)
    if (!code || !Object.hasOwn(EXTERNAL_GUILD_RESULTS, code))
        return null

    const error_id = params.get('id')

    return {
        ...EXTERNAL_GUILD_RESULTS[code],
        // The alert renders HTML: show only an id that looks like one.
        error_id: error_id && ERROR_ID.test(error_id) ? error_id : null,
    }
}

/** `url` with `external_guild=<code>` set, keeping its other query params and hash. */
export function with_external_guild_result(url:string, code:string, origin:string):string {
    const target = new URL(url, origin)
    target.searchParams.set(EXTERNAL_GUILD_PARAM, code)

    return target.origin === origin ?
        `${target.pathname}${target.search}${target.hash}` :
        target.toString()
}

/**
 * A caller-supplied return URL, only when it stays on this site, as a path.
 * A full URL of this site is read as its path. Anything else (another host,
 * `//host`, `javascript:`) is null so the page can't be used as an open
 * redirect.
 */
export function local_return_url(raw:string | null, origin:string):string | null {
    if (!raw)
        return null

    let target:URL
    try {
        target = new URL(raw, origin)
    } catch (_) {
        return null
    }

    if (target.origin !== origin)
        return null

    return local_path(`${target.pathname}${target.search}${target.hash}`, '') || null
}

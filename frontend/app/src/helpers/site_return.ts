import { get_app_url } from '@helpers/env'
import { local_return_url } from '@helpers/external_guild_join'

/**
 * A return target from a link or a cookie, as a path of this site, or null.
 *
 * Pages pass a path or a full URL of this site (`Astro.url`, or `get_app_url()` behind a proxy), so both the
 * request's origin and the site's own address are accepted. Another host, `//host`, a scheme such as
 * `javascript:`, or anything `local_path` refuses is null, so a sign-in or pilot round trip can't be used to
 * send a pilot off the site.
 */
export function site_return_path(raw: string | null | undefined, request_origin: string): string | null {
    if (!raw)
        return null

    const origins = [request_origin]
    try {
        origins.push(new URL(get_app_url()).origin)
    } catch (_) {
        // No site address configured (tests, local builds): the request's origin is enough.
    }

    for (const origin of origins) {
        const path = local_return_url(raw, origin)
        if (path)
            return path
    }

    return null
}

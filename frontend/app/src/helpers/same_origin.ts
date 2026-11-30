/**
 * Cross-site request forgery guard for the website.
 *
 * The site is authenticated by the `auth_token` cookie, and Astro's own
 * `checkOrigin` is off (behind the proxy the request URL is not the public
 * origin). Without a check, any other website could auto-submit a form to a
 * partial (`/partials/...`) or a page that changes something, and the
 * browser would send the pilot's cookie with it.
 *
 * A write (anything but GET/HEAD/OPTIONS) is refused when the browser says
 * it came from another site: an `Origin` that isn't ours, or, when a browser
 * sends no `Origin`, `Sec-Fetch-Site` other than same-origin. Requests with
 * neither header aren't from a browser page, so no cookie is being forged.
 */

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

/** Origins this request may legitimately come from. */
export function allowed_origins(request: Request, site: string | undefined = import.meta.env.SITE): Set<string> {
    const origins = new Set<string>([new URL(request.url).origin])
    if (site) origins.add(new URL(site).origin)

    // Behind the proxy the request URL can be http:// while pages load over https://.
    const host = request.headers.get('x-forwarded-host') ?? request.headers.get('host')
    if (host) {
        const proto = request.headers.get('x-forwarded-proto')
        origins.add(`${proto ?? 'https'}://${host}`)
        if (!proto) origins.add(`http://${host}`)
    }
    return origins
}

/** True when a browser sent this write from another site. */
export function is_cross_site_write(request: Request, site: string | undefined = import.meta.env.SITE): boolean {
    if (SAFE_METHODS.has(request.method.toUpperCase())) return false

    const origin = request.headers.get('origin')
    if (origin) return !allowed_origins(request, site).has(origin)

    const fetch_site = request.headers.get('sec-fetch-site')
    if (fetch_site) return fetch_site !== 'same-origin' && fetch_site !== 'none'

    return false
}

/** A placeholder origin to parse against: only the path, query and hash are kept. */
const BASE = 'http://local.invalid'

/** A backslash (a browser reads `/\host` as `//host`) or a control character (a browser drops tabs and line breaks). */
const UNSAFE_CHARACTERS = /[\\\u0000-\u001f\u007f]/

/**
 * Where a redirect may send a pilot: a path on this site, or `fallback`.
 *
 * A path that arrives in the URL (`?route=`, `?redirect=`, `?return=`) is text anyone can write into a link. It
 * is refused when it could leave the site or run as script: a scheme (`https:`, `javascript:`, `data:`), another
 * host (`//host`, `/\host`, `/.//host`), or a relative path.
 *
 * What comes back is the parsed path, query and hash. It is URL-encoded (no `<`, `>` or `"`), so it is safe in
 * `Astro.redirect`, an attribute, or an inline script (`define:vars`). `fallback` comes back as given: pass a
 * path of this site.
 */
export function local_path(raw: string | null | undefined, fallback: string = '/'): string {
    if (typeof raw !== 'string' || !raw.startsWith('/') || UNSAFE_CHARACTERS.test(raw)) return fallback

    let url: URL
    try {
        url = new URL(raw, BASE)
    } catch {
        return fallback
    }
    if (url.origin !== BASE || url.pathname.startsWith('//')) return fallback

    return `${url.pathname}${url.search}${url.hash}`
}

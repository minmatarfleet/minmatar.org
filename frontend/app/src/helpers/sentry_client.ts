/**
 * What the browser Sentry SDK drops, and who it reports as the user
 * (sentry.client.config.js, #3399). docs/architecture/monitoring.md lists the
 * filters and why each one stays.
 *
 * Only noise that isn't ours is dropped: errors thrown by browser extensions,
 * events from crawlers and headless browsers, and the view-transition
 * rejections browsers raise when a soft navigation is skipped. Everything
 * else reaches Sentry, including errors without a stack trace.
 */

/**
 * Messages the browser raises when the ClientRouter's view transition is
 * skipped or aborted (tab hidden, a second navigation). The navigation still
 * happens; nothing is broken. The SDK also drops "Script error." (a
 * cross-origin script with no details) and two ResizeObserver/googletag
 * messages by default (InboundFilters).
 */
export const IGNORE_ERRORS: (string | RegExp)[] = [
    'Transition was aborted because of invalid state',
    // "View transition was skipped because document visibility state is hidden" (MINMATAR-FRONTEND-EG)
    /transition was skipped/i,
    /AbortError: Transition was skipped/,
    /InvalidStateError: Transition was aborted/,
    // Astro's router rejects a view transition while the tab is hidden (MINMATAR-FRONTEND-GE)
    /Skipped ViewTransition due to document being hidden/,
]

/** Script URLs that belong to a browser extension, not the website. */
export const EXTENSION_URL = /^(?:chrome|moz|safari|safari-web|ms-browser)-extension:\/\/|^webkit-masked-url:\/\//i

/** Crawlers, link previewers and headless browsers. They run our scripts in odd environments. */
export const CRAWLER_USER_AGENT = /(?:bot|crawler|spider|crawling)\b|HeadlessChrome|Lighthouse|PhantomJS|facebookexternalhit|Slurp|BingPreview|Prerender/i

/**
 * "Obscura", a headless browser with an ordinary user agent: its own page
 * script shows in the stack (MINMATAR-FRONTEND-MS, 600 events in two weeks).
 */
export const HEADLESS_SCRIPT = /^<obscura:/i

interface StackFrame { filename?: string }
interface SentryEventLike {
    message?:   string;
    exception?: { values?: { stacktrace?: { frames?: StackFrame[] } }[] };
    request?:   { url?: string; headers?: Record<string, string> };
    breadcrumbs?: { data?: Record<string, any> }[];
}

/** The frame that threw: Sentry lists frames oldest first. */
function top_frame_url(event: SentryEventLike): string | undefined {
    const values = event.exception?.values ?? []
    for (let i = values.length - 1; i >= 0; i--) {
        const frames = values[i].stacktrace?.frames ?? []
        for (let j = frames.length - 1; j >= 0; j--) {
            const filename = frames[j].filename
            if (filename && filename !== '<anonymous>' && filename !== '[native code]') return filename
        }
    }
    return undefined
}

export function is_extension_error(event: SentryEventLike): boolean {
    const url = top_frame_url(event)
    return Boolean(url && EXTENSION_URL.test(url))
}

export function is_crawler(user_agent: string | undefined | null): boolean {
    return Boolean(user_agent && CRAWLER_USER_AGENT.test(user_agent))
}

/** True when a headless browser's own script is anywhere in the stack. */
export function is_headless_browser(event: SentryEventLike): boolean {
    return (event.exception?.values ?? []).some((value) =>
        value.stacktrace?.frames?.some((frame) => HEADLESS_SCRIPT.test(frame.filename ?? '')))
}

const ASSET_SEARCH = /(\/assets[^?"\s]*\?(?:[^"\s#]*&)?find=)[^&#"\s]*/g

/** A search on the Assets pages names a pilot or a place (docs/idle-assets.md): it leaves the page's address and the trail of requests. */
function drop_asset_searches(event: SentryEventLike): void {
    const clean = (value: string): string => value.replace(ASSET_SEARCH, '$1[redacted]')
    if (event.request?.url) event.request.url = clean(event.request.url)
    for (const { data } of event.breadcrumbs ?? []) {
        for (const [name, value] of Object.entries(data ?? {})) if (data && typeof value === 'string') data[name] = clean(value)
    }
}

/** `beforeSend`: drop extension and crawler noise, keep the rest unchanged. */
export function before_send<E extends SentryEventLike>(
    event: E,
    user_agent: string | undefined = typeof navigator === 'undefined' ? undefined : navigator.userAgent,
): E | null {
    if (is_extension_error(event)) return null
    if (is_headless_browser(event)) return null
    if (is_crawler(event.request?.headers?.['User-Agent'] ?? user_agent)) return null
    drop_asset_searches(event)
    return event
}

/** The `<meta>` Viewport.astro renders with the signed-in pilot's site user id. */
export const MONITORING_USER_META = 'monitoring-user-id'

/**
 * The signed-in pilot's site user id, or null when signed out. It is the same
 * opaque number PostHog identifies pilots by: no name, email or character.
 */
export function monitoring_user_id(doc: Pick<Document, 'querySelector'>): string | null {
    const content = doc.querySelector(`meta[name="${MONITORING_USER_META}"]`)?.getAttribute('content')
    return content && /^\d+$/.test(content) ? content : null
}

interface SetsUser { setUser(user: { id: string } | null): void }

/** Tag events with the pilot's user id, or clear it after sign-out. */
export function apply_monitoring_user(sentry: SetsUser, doc: Pick<Document, 'querySelector'>): void {
    const id = monitoring_user_id(doc)
    sentry.setUser(id ? { id } : null)
}

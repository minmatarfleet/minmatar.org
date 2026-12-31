/**
 * The site's Content-Security-Policy, sent report-only for now: browsers
 * block nothing, they report what the policy would have blocked to
 * /api/csp-report (src/pages/api/csp-report.ts), which logs a short line per
 * new kind of violation. Once the reports are quiet the header switches to
 * enforcing (docs/frontend-design.md, "Content-Security-Policy").
 */

export const CSP_REPORT_PATH = '/api/csp-report'

// Third parties the pages load scripts and styles from today.
const SCRIPT_HOSTS = [
    'https://cdn.jsdelivr.net',
    'https://cdnjs.cloudflare.com',
    'https://ajax.googleapis.com',
    'https://www.googletagmanager.com',
    'https://us.i.posthog.com',
    'https://us-assets.i.posthog.com',
]

const CONNECT_HOSTS = [
    'blob:',
    'https://us.i.posthog.com',
    'https://us-assets.i.posthog.com',
    'https://*.google-analytics.com',
    'https://*.analytics.google.com',
    'https://www.googletagmanager.com',
    'https://cdn.jsdelivr.net',
    // 3D ships in the fitting ring (helpers/ship_model.ts) and model-viewer's decoders.
    'https://estamelgg.github.io',
    'https://www.gstatic.com',
    // Member media uploads PUT straight to the storage bucket (media_upload.ts).
    'https://*.backblazeb2.com',
]

const FRAME_HOSTS = [
    'https://www.youtube.com',
    'https://www.youtube-nocookie.com',
    'https://www.tiktok.com',
    'https://player.twitch.tv',
    'https://clips.twitch.tv',
    // Reddit video posts in the content viewer.
    'https://embed.reddit.com',
]

/** The policy, for a site whose API is at api_url. */
export function content_security_policy(api_url: string): string {
    let api_origin = ''
    try {
        api_origin = new URL(api_url).origin
    } catch {
        api_origin = ''
    }
    const api = api_origin ? [api_origin] : []
    const directives: [string, string[]][] = [
        ['default-src', ["'self'"]],
        // Alpine evaluates its expressions and many pages have inline
        // scripts: both stay allowed until nonces and Alpine's CSP build.
        ['script-src', ["'self'", "'unsafe-inline'", "'unsafe-eval'", ...SCRIPT_HOSTS]],
        ['style-src', ["'self'", "'unsafe-inline'", 'https://cdn.jsdelivr.net', 'https://cdnjs.cloudflare.com']],
        ['font-src', ["'self'", 'data:', 'https://cdn.jsdelivr.net']],
        // EVE, Discord, Reddit and YouTube images and pilot-supplied links.
        ['img-src', ["'self'", 'data:', 'blob:', 'https:']],
        ['media-src', ["'self'", 'blob:', 'https:']],
        ['connect-src', ["'self'", ...api, ...CONNECT_HOSTS]],
        ['frame-src', FRAME_HOSTS],
        ['worker-src', ["'self'", 'blob:']],
        ['frame-ancestors', ["'self'"]],
        ['object-src', ["'none'"]],
        ['base-uri', ["'self'"]],
        ['form-action', ["'self'", ...api, 'https://discord.com', 'https://login.eveonline.com']],
        ['report-uri', [CSP_REPORT_PATH]],
    ]
    return directives.map(([name, values]) => `${name} ${values.join(' ')}`).join('; ')
}

export const CSP_HEADER = 'Content-Security-Policy-Report-Only'

/** Add the policy to a page response; leaves API routes and redirects alone. */
export function add_csp(response: Response, api_url: string, request?: Request): Response {
    const type = response.headers.get('content-type') ?? ''
    // htmx partials are swapped into a page that already has the policy.
    if (!type.includes('text/html') || response.headers.has(CSP_HEADER) || request?.headers.get('hx-request'))
        return response
    try {
        response.headers.set(CSP_HEADER, content_security_policy(api_url))
    } catch {
        // A response with immutable headers (a fetched upstream body) keeps its own.
    }
    return response
}

type Violation = {
    directive: string
    blocked: string
    page: string
}

/** The parts of a CSP report worth logging: no query strings, no samples. */
export function summarise_report(body: unknown): Violation | null {
    const report = (body as any)?.['csp-report'] ?? (Array.isArray(body) ? (body[0] as any)?.body : null)
    if (!report || typeof report !== 'object')
        return null
    // Reports come from anyone: keep log lines printable and on one line.
    const printable = (text: string) => text.replace(/[^\x20-\x7e]/g, '')
    const strip = (value: unknown): string => {
        const text = printable(typeof value === 'string' ? value : '')
        try {
            const url = new URL(text)
            return `${url.origin}${url.pathname}`.slice(0, 200)
        } catch {
            return text.slice(0, 60)
        }
    }
    const directive = printable(String(report['effective-directive'] ?? report.effectiveDirective ?? report['violated-directive'] ?? '')).split(' ')[0].slice(0, 40)
    if (!directive)
        return null
    return {
        directive,
        blocked: strip(report['blocked-uri'] ?? report.blockedURL),
        page: strip(report['document-uri'] ?? report.documentURL),
    }
}

/**
 * Logs each kind of violation once an hour, and at most MAX_LINES_PER_HOUR
 * lines in all, so neither a busy page nor a stream of made-up reports can
 * flood the log.
 */
export const MAX_LINES_PER_HOUR = 200

export function new_report_logger(now: () => number = Date.now, log: (line: string) => void = console.log) {
    const seen = new Map<string, number>()
    const HOUR = 60 * 60 * 1000
    let window_start = now()
    let lines = 0
    return (violation: Violation) => {
        const key = `${violation.directive} ${violation.blocked}`
        const last = seen.get(key)
        if (last !== undefined && now() - last < HOUR)
            return false
        if (now() - window_start >= HOUR) {
            window_start = now()
            lines = 0
        }
        if (lines >= MAX_LINES_PER_HOUR)
            return false
        lines++
        if (seen.size > 1000) seen.clear()
        seen.set(key, now())
        log(`CSP report-only: ${violation.directive} would block ${violation.blocked || '(inline)'} on ${violation.page}`)
        return true
    }
}

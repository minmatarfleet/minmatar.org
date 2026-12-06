/**
 * Sentry tunnel: the browser SDK posts its envelopes to our own domain
 * (`SENTRY_TUNNEL_PATH`) and the website forwards them to Sentry, so ad
 * blockers that block *.sentry.io don't eat error reports (#3399).
 *
 * It is not an open proxy. An envelope is forwarded only when the DSN in its
 * header is our own (same host, project and public key as `PUBLIC_SENTRY_DSN`),
 * and only to that DSN's envelope endpoint. Bodies over `MAX_ENVELOPE_BYTES`
 * are refused. The visitor's IP and cookies are not forwarded: Sentry sees the
 * website's server as the sender.
 */

export const SENTRY_TUNNEL_PATH = '/api/relay'

/** Replay segments are the largest envelopes; they arrive compressed and far below this. */
export const MAX_ENVELOPE_BYTES = 1024 * 1024

const UPSTREAM_TIMEOUT_MS = 10_000

/** Sentry response headers the SDK reads to back off. */
const PASSTHROUGH_HEADERS = ['retry-after', 'x-sentry-rate-limits', 'content-type']

export interface SentryDsn {
    protocol:   string;
    host:       string;
    path:       string;
    project_id: string;
    public_key: string;
}

/** Parse `https://<public_key>@<host>[/<path>]/<project_id>`, or null when it isn't a DSN. */
export function parse_dsn(dsn: unknown): SentryDsn | null {
    if (typeof dsn !== 'string' || !dsn) return null

    let url: URL
    try {
        url = new URL(dsn)
    } catch {
        return null
    }

    if (url.protocol !== 'https:' && url.protocol !== 'http:') return null
    if (!url.username) return null

    const segments = url.pathname.split('/').filter(Boolean)
    const project_id = segments.pop()
    if (!project_id || !/^\d+$/.test(project_id)) return null

    return {
        protocol:   url.protocol,
        host:       url.host.toLowerCase(),
        path:       segments.length ? `/${segments.join('/')}` : '',
        project_id,
        public_key: url.username,
    }
}

export function same_dsn(a: SentryDsn, b: SentryDsn): boolean {
    return a.protocol === b.protocol
        && a.host === b.host
        && a.path === b.path
        && a.project_id === b.project_id
        && a.public_key === b.public_key
}

/** The configured DSN's envelope endpoint. The key travels in the envelope header. */
export function envelope_url(dsn: SentryDsn): string {
    return `${dsn.protocol}//${dsn.host}${dsn.path}/api/${dsn.project_id}/envelope/`
}

/** The `dsn` from an envelope's first line (its JSON header), or null. */
export function envelope_header_dsn(body: Uint8Array): string | null {
    const newline = body.indexOf(0x0a)
    const header = new TextDecoder().decode(newline === -1 ? body : body.subarray(0, newline))

    try {
        const parsed = JSON.parse(header)
        return typeof parsed?.dsn === 'string' ? parsed.dsn : null
    } catch {
        return null
    }
}

/** Read the body, giving up as soon as it passes `limit` bytes. Null when too large. */
export async function read_limited(request: Request, limit: number): Promise<Uint8Array | null> {
    const declared = Number(request.headers.get('content-length'))
    if (Number.isFinite(declared) && declared > limit) return null
    if (!request.body) return new Uint8Array()

    const reader = request.body.getReader()
    const chunks: Uint8Array[] = []
    let total = 0

    for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        total += value.byteLength
        if (total > limit) {
            await reader.cancel().catch(() => {})
            return null
        }
        chunks.push(value)
    }

    const body = new Uint8Array(total)
    let offset = 0
    for (const chunk of chunks) {
        body.set(chunk, offset)
        offset += chunk.byteLength
    }
    return body
}

function text(status: number, message: string): Response {
    return new Response(message, { status, headers: { 'Content-Type': 'text/plain' } })
}

/**
 * Forward one envelope to Sentry when it belongs to `configured_dsn`.
 *
 * 404 when Sentry isn't configured, 413 when too large, 400 when the envelope
 * has no readable DSN, 403 when the DSN is someone else's, 502 when Sentry
 * can't be reached. Otherwise Sentry's own status and back-off headers.
 */
export async function relay_envelope(
    request: Request,
    configured_dsn: string | undefined,
    fetch_impl: typeof fetch = fetch,
): Promise<Response> {
    const ours = parse_dsn(configured_dsn)
    if (!ours) return text(404, 'Not found')

    const body = await read_limited(request, MAX_ENVELOPE_BYTES)
    if (!body) return text(413, 'Envelope too large')

    const theirs = parse_dsn(envelope_header_dsn(body))
    if (!theirs) return text(400, 'Envelope has no DSN')
    if (!same_dsn(ours, theirs)) return text(403, 'Unknown DSN')

    let upstream: Response
    try {
        upstream = await fetch_impl(envelope_url(ours), {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-sentry-envelope' },
            // A plain ArrayBuffer: TypeScript's BodyInit won't take Uint8Array<ArrayBufferLike>.
            body: body.buffer.slice(body.byteOffset, body.byteOffset + body.byteLength) as ArrayBuffer,
            signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
        })
    } catch (error) {
        console.error(`Sentry tunnel: ${error instanceof Error ? error.message : String(error)}`)
        return text(502, 'Sentry unreachable')
    }

    const headers = new Headers()
    for (const name of PASSTHROUGH_HEADERS) {
        const value = upstream.headers.get(name)
        if (value) headers.set(name, value)
    }

    return new Response(await upstream.arrayBuffer(), { status: upstream.status, headers })
}

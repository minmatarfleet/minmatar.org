import type { APIRoute } from 'astro'
import { get_request_user } from '@helpers/request_user'
import { get_app_url, get_internal_api_url } from '@helpers/env'
import { allowed_origins } from '@helpers/same_origin'
import { forwarded_for } from '@helpers/forwarded_for'

/**
 * Same-origin API calls for client scripts that act as the signed-in pilot
 * (notification preferences, Learning Center progress, page progress).
 *
 * The browser calls `/api/session/<path>` with no Authorization header; this
 * route reads the httpOnly `auth_token` cookie and forwards the call to
 * `${API_URL}/api/<path>` with it, so the token never reaches page markup or
 * client config. Only the calls listed in SESSION_CALLS are forwarded.
 */

const SEGMENT = String.raw`[A-Za-z0-9_.~%-]+`
const PAGE_KEY = String.raw`${SEGMENT}(?:/${SEGMENT})*`

/** Exactly the calls the client scripts make. Anything else is 404. */
export const SESSION_CALLS: ReadonlyArray<{ method: string, path: RegExp }> = [
    // NotificationPreferencesAlpine
    { method: 'GET', path: /^notifications\/preferences$/ },
    { method: 'PUT', path: /^notifications\/preferences$/ },
    { method: 'POST', path: new RegExp(`^notifications/topics/${SEGMENT}$`) },
    { method: 'DELETE', path: new RegExp(`^notifications/topics/${SEGMENT}$`) },
    // LearningAlpine and helpers/learning/localStore
    { method: 'PUT', path: /^learning\/persona$/ },
    { method: 'POST', path: /^learning\/import$/ },
    { method: 'POST', path: new RegExp(`^learning/learnings/${SEGMENT}/complete$`) },
    // PageProgressTracker
    { method: 'POST', path: /^page-progress\/import$/ },
    { method: 'GET', path: new RegExp(`^page-progress/${PAGE_KEY}$`) },
    { method: 'POST', path: new RegExp(`^page-progress/${PAGE_KEY}/sections/${SEGMENT}/read$`) },
    { method: 'POST', path: new RegExp(`^page-progress/${PAGE_KEY}/ack$`) },
]

const PREFIX = '/api/session/'

/** `.`/`..` segments, encoded ones, encoded slashes or backslashes never reach the API. */
const UNSAFE_PATH = /(?:^|\/)\.{1,2}(?:\/|$)|%2e|%2f|%5c|\\/i

/** The API path (after /api/) for this request, still percent-encoded, or null. */
export function session_api_path(request_url: URL): string | null {
    if (!request_url.pathname.startsWith(PREFIX)) return null
    const path = request_url.pathname.slice(PREFIX.length)
    if (!path || UNSAFE_PATH.test(path)) return null
    return path
}

export function is_session_call(method: string, path: string): boolean {
    return SESSION_CALLS.some((call) => call.method === method && call.path.test(path))
}

function app_origin(): string | null {
    try {
        return new URL(get_app_url()).origin
    } catch {
        return null
    }
}

/** A write from another site, or one a browser didn't send from our own pages. */
export function is_foreign_write(request: Request): boolean {
    if (request.method === 'GET') return false

    const origin = request.headers.get('origin')
    if (origin) {
        const ours = allowed_origins(request)
        const app = app_origin()
        if (app) ours.add(app)
        if (!ours.has(origin)) return true
    }

    const fetch_site = request.headers.get('sec-fetch-site')
    if (fetch_site && fetch_site !== 'same-origin') return true

    return false
}

const status = (code: number, text: string) => new Response(text, { status: code })

export const ALL: APIRoute = async ({ request, cookies, locals }) => {
    const method = request.method.toUpperCase()
    const url = new URL(request.url)

    const path = session_api_path(url)
    if (!path || !is_session_call(method, path))
        return status(404, 'Not found')

    if (is_foreign_write(request))
        return status(403, 'Cross-site request refused')

    const { auth_token } = get_request_user({ cookies, locals })
    if (!auth_token)
        return status(401, 'Signed out')

    let body: string | undefined
    if (method !== 'GET') {
        const text = await request.text()
        if (text) {
            const content_type = request.headers.get('content-type') ?? ''
            if (!/^application\/json\b/i.test(content_type))
                return status(415, 'Expected application/json')
            body = text
        }
    }

    const headers: Record<string, string> = {
        'Authorization': `Bearer ${auth_token}`,
        'Accept': 'application/json',
        // The pilot's address, so the API and nginx limits count per visitor,
        // not per website server.
        ...forwarded_for(request),
    }
    if (body !== undefined) headers['Content-Type'] = 'application/json'

    let upstream: Response
    try {
        upstream = await fetch(`${get_internal_api_url()}/api/${path}${url.search}`, { method, headers, body })
    } catch (error) {
        console.error(`Session API ${method} /api/${path} failed: ${(error as Error).message}`)
        return status(502, 'Bad gateway')
    }

    const response_headers: Record<string, string> = {}
    const content_type = upstream.headers.get('content-type')
    if (content_type) response_headers['Content-Type'] = content_type

    // 204 and 304 responses carry no body.
    const response_body = upstream.status === 204 || upstream.status === 304 ? null : await upstream.text()
    return new Response(response_body, { status: upstream.status, headers: response_headers })
}

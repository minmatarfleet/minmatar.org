// @vitest-environment node
// Node's Request keeps Origin and Sec-Fetch-Site, which a browser-like environment drops.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ALL, is_session_call, session_api_path } from '@/pages/api/session/[...path]'

// Client scripts call /api/session/<path>; the route adds the session cookie's token server-side.

const encode = (value: object) => Buffer.from(JSON.stringify(value)).toString('base64url')
const TOKEN = `${encode({ alg: 'HS256', typ: 'JWT' })}.${encode({ user_id: 42, username: 'pilot' })}.signature`

function call(path: string, init: RequestInit & { cookie?: string | null } = {}) {
    const { cookie = TOKEN, ...request_init } = init
    const request = new Request(`http://localhost/api/session/${path}`, request_init)
    const cookies = {
        has: (name: string) => name === 'auth_token' && cookie !== null,
        get: (name: string) => (name === 'auth_token' && cookie !== null ? { value: cookie } : undefined),
    }
    return ALL({ request, cookies, locals: {} } as unknown as Parameters<typeof ALL>[0]) as Promise<Response>
}

function stub_upstream(body = '{"ok":true}', status = 200) {
    const fetch = vi.fn(async (_url: string, _init?: RequestInit) =>
        new Response(status === 204 ? null : body, { status, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetch)
    return fetch
}

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

describe('session API route', () => {
    it('forwards an allowed call with the bearer token, method, body and query', async () => {
        const fetch = stub_upstream('[{"feature":"fleets"}]')
        const response = await call('notifications/preferences', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', Origin: 'http://localhost', 'Sec-Fetch-Site': 'same-origin' },
            body: '{"preferences":[]}',
        })
        expect(response.status).toBe(200)
        expect(response.headers.get('Content-Type')).toContain('application/json')
        expect(await response.text()).toBe('[{"feature":"fleets"}]')

        const [url, init] = fetch.mock.calls[0]
        expect(String(url)).toMatch(/\/api\/notifications\/preferences$/)
        expect(init?.method).toBe('PUT')
        expect(init?.body).toBe('{"preferences":[]}')
        expect((init?.headers as Record<string, string>).Authorization).toBe(`Bearer ${TOKEN}`)
    })

    it('forwards the page progress status call with its query string', async () => {
        const fetch = stub_upstream('{"percent":50}')
        const response = await call('page-progress/guides/fw-basics?version=v1&sections=a,b')
        expect(response.status).toBe(200)
        expect(String(fetch.mock.calls[0][0])).toMatch(/\/api\/page-progress\/guides\/fw-basics\?version=v1&sections=a,b$/)
    })

    it('passes the upstream status through, including 204 with no body', async () => {
        stub_upstream('', 204)
        const response = await call('notifications/topics/fleet_starting', { method: 'DELETE', headers: { Origin: 'http://localhost' } })
        expect(response.status).toBe(204)
    })

    it('is 404 for a path or method that is not on the list', async () => {
        const fetch = stub_upstream()
        expect((await call('users/me')).status).toBe(404)
        expect((await call('notifications/preferences', { method: 'DELETE' })).status).toBe(404)
        expect((await call('learning/learnings/x/complete')).status).toBe(404)
        expect((await call('page-progress/../users/me')).status).toBe(404)
        expect((await call('page-progress/%2e%2e/users')).status).toBe(404)
        expect(fetch).not.toHaveBeenCalled()
    })

    it('is 401 without a session cookie', async () => {
        const fetch = stub_upstream()
        expect((await call('notifications/preferences', { cookie: null })).status).toBe(401)
        expect(fetch).not.toHaveBeenCalled()
    })

    it('is 403 for a cross-origin POST', async () => {
        const fetch = stub_upstream()
        const cross_origin = await call('learning/import', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Origin: 'https://evil.example' },
            body: '{}',
        })
        expect(cross_origin.status).toBe(403)
        const cross_site = await call('learning/import', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'Sec-Fetch-Site': 'cross-site' },
            body: '{}',
        })
        expect(cross_site.status).toBe(403)
        expect(fetch).not.toHaveBeenCalled()
    })

    it('is 415 for a body that is not JSON', async () => {
        const fetch = stub_upstream()
        const response = await call('learning/persona', {
            method: 'PUT',
            headers: { 'Content-Type': 'text/plain', Origin: 'http://localhost' },
            body: 'persona=alliance',
        })
        expect(response.status).toBe(415)
        expect(fetch).not.toHaveBeenCalled()
    })

    it('lists exactly the calls the client scripts make', () => {
        const allowed: [string, string][] = [
            ['GET', 'notifications/preferences'],
            ['PUT', 'notifications/preferences'],
            ['POST', 'notifications/topics/fleet_starting'],
            ['DELETE', 'notifications/topics/fleet_starting'],
            ['PUT', 'learning/persona'],
            ['POST', 'learning/import'],
            ['POST', 'learning/learnings/fw-plexing/complete'],
            ['POST', 'page-progress/import'],
            ['GET', 'page-progress/alliance/values'],
            ['POST', 'page-progress/guides/fw-basics/sections/intro%20part/read'],
            ['POST', 'page-progress/newsletter/2026-12/ack'],
        ]
        for (const [method, path] of allowed) expect(is_session_call(method, path), `${method} ${path}`).toBe(true)

        const refused: [string, string][] = [
            ['GET', 'users/me'],
            ['POST', 'notifications/preferences'],
            ['GET', 'learning/persona'],
            ['DELETE', 'page-progress/alliance/values'],
            ['POST', 'notifications/topics/a/b'],
        ]
        for (const [method, path] of refused) expect(is_session_call(method, path), `${method} ${path}`).toBe(false)
    })

    it('never puts dot segments or encoded slashes in the upstream path', () => {
        expect(session_api_path(new URL('http://localhost/api/session/page-progress/a%5Cb'))).toBeNull()
        expect(session_api_path(new URL('http://localhost/api/session/page-progress/a%2Fb'))).toBeNull()
        expect(session_api_path(new URL('http://localhost/api/session/'))).toBeNull()
        expect(session_api_path(new URL('http://localhost/api/session/learning/import'))).toBe('learning/import')
    })
})

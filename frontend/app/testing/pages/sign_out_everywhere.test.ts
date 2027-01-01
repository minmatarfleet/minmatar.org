// @vitest-environment node
import { afterEach, describe, expect, it, vi } from 'vitest'
import { POST } from '@/pages/auth/sign_out_everywhere'

// The account page's "Sign out everywhere" form: ends every sign-in, then this browser's.

const encode = (value: object) => Buffer.from(JSON.stringify(value)).toString('base64url')
const TOKEN = `${encode({ alg: 'HS256', typ: 'JWT' })}.${encode({ user_id: 42, username: 'pilot' })}.signature`

function post(jar: Record<string, string>, headers: Record<string, string> = {}) {
    const set: Record<string, string> = {}
    const deleted: string[] = []
    const cookies = {
        has: (name: string) => name in jar,
        get: (name: string) => (name in jar ? { value: jar[name] } : undefined),
        set: (name: string, value: string) => { set[name] = value },
        delete: (name: string) => { deleted.push(name) },
    }
    const redirect = (to: string, status: number) => new Response(null, { status, headers: { Location: to } })
    const request = new Request('http://localhost/auth/sign_out_everywhere', { method: 'POST', headers })
    const response = POST({ request, cookies, locals: {}, redirect } as unknown as Parameters<typeof POST>[0]) as Promise<Response>
    return { response, set, deleted }
}

function stub_api(status = 204) {
    const fetch = vi.fn(async (_url: string, _init?: RequestInit) =>
        new Response(status === 204 ? null : '{"detail":"down"}', { status, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetch)
    return fetch
}

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

describe('sign out everywhere', () => {
    it('ends every sign-in, then signs this browser out', async () => {
        const fetch = stub_api()
        const { response } = post({ auth_token: TOKEN })
        const result = await response
        expect(result.status).toBe(303)
        expect(result.headers.get('Location')).toBe('/auth/logout/')
        const [url, init] = fetch.mock.calls[0]
        expect(url).toMatch(/\/api\/users\/sign-out-everywhere$/)
        expect(init?.method).toBe('POST')
        expect((init?.headers as Record<string, string>).Authorization).toBe(`Bearer ${TOKEN}`)
    })

    it('forgets this browser\'s push subscription; the API deletes it', async () => {
        const fetch = stub_api()
        const { response, deleted } = post({ auth_token: TOKEN, subscription_id: '7' })
        await response
        expect(fetch).toHaveBeenCalledTimes(1)
        expect(fetch.mock.calls[0][0]).toMatch(/sign-out-everywhere$/)
        expect(deleted).toContain('subscription_id')
    })

    it('stays signed in and says so when the API fails', async () => {
        stub_api(500)
        vi.spyOn(console, 'log').mockImplementation(() => {})
        const { response, set } = post({ auth_token: TOKEN })
        const result = await response
        expect(result.headers.get('Location')).toBe('/account/')
        expect(set.middleware_error).toBeTruthy()
    })

    it('sends a signed-out visitor home', async () => {
        const fetch = stub_api()
        const result = await post({}).response
        expect(result.headers.get('Location')).toBe('/')
        expect(fetch).not.toHaveBeenCalled()
    })

    it('answers an htmx request with HX-Redirect', async () => {
        stub_api()
        const result = await post({ auth_token: TOKEN }, { 'HX-Request': 'true' }).response
        expect(result.status).toBe(204)
        expect(result.headers.get('HX-Redirect')).toBe('/auth/logout/')
        expect(result.headers.get('Location')).toBeNull()
    })

    it('stays on the page and says so in an htmx request when the API fails', async () => {
        stub_api(500)
        vi.spyOn(console, 'log').mockImplementation(() => {})
        const { response, set } = post({ auth_token: TOKEN }, { 'HX-Request': 'true' })
        const result = await response
        expect(result.headers.get('HX-Redirect')).toBeNull()
        expect(JSON.parse(result.headers.get('HX-Trigger')!)['toast:show']).toMatchObject({ tone: 'failed', action: { repeat: true } })
        expect(set.middleware_error).toBeUndefined()
    })
})

// @vitest-environment node
// A sign-in token is kept only when this browser started the sign-in: /auth/start puts a random state in a
// cookie and through Discord; /auth/login and /friend/login need the same state back.
import { App } from 'astro/app'
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test, vi } from 'vitest'

vi.mock('@helpers/env', async (original) => ({
    ...(await original<object>()),
    get_public_api_url: () => 'https://api.minmatar.org',
    get_discord_oauth_login_action: () => 'https://api.minmatar.org/api/users/login',
    get_discord_oauth_redirect_url: () => 'https://my.minmatar.org/auth/login',
    get_friend_oauth_redirect_url: () => 'https://my.minmatar.org/friend/login',
}))
vi.mock('@helpers/api.minmatar.org/characters', () => ({ get_characters: async () => [] }))

import StartPage from '@/pages/auth/start.astro'
import LoginPage from '@/pages/auth/login.astro'
import FriendLoginPage from '@/pages/friend/login.astro'

const STATE = 'abcdefghijklmnopqrstuvwxyz012345'
const jwt = () => {
    const part = (o: object) => Buffer.from(JSON.stringify(o)).toString('base64url')
    return `${part({ alg: 'HS256' })}.${part({ user_id: 1, username: 'pilot', avatar: '' })}.sig`
}

async function respond(page: any, url: string, cookie = '') {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(page, {
        request: new Request(`http://localhost${url}`, { headers: cookie ? { cookie } : {} }),
    })
    return { response, cookies: [...App.getSetCookieFromResponse(response)] }
}

describe('/auth/start', () => {
    test('remembers a random state and sends it to the backend login', async () => {
        const { response, cookies } = await respond(StartPage, '/auth/start')
        const location = new URL(response.headers.get('location') ?? '')
        const state = location.searchParams.get('state') ?? ''

        expect(location.origin + location.pathname).toBe('https://api.minmatar.org/api/users/login')
        expect(location.searchParams.get('redirect_url')).toBe('https://my.minmatar.org/auth/login')
        expect(state.length).toBeGreaterThanOrEqual(16)
        const set = cookies.find(c => c.startsWith('login_state='))
        expect(set).toContain(state)
        expect(set).toContain('HttpOnly')
    })

    test('the friend flow returns to the friend page, and every start is new', async () => {
        const first = await respond(StartPage, '/auth/start?flow=friend')
        const second = await respond(StartPage, '/auth/start?flow=friend')
        const url = new URL(first.response.headers.get('location') ?? '')
        expect(url.searchParams.get('redirect_url')).toBe('https://my.minmatar.org/friend/login')
        expect(url.searchParams.get('state')).not.toBe(new URL(second.response.headers.get('location') ?? '').searchParams.get('state'))
    })
})

describe.each([
    ['/auth/login', LoginPage, 'auth_token'],
    ['/friend/login', FriendLoginPage, 'guest_auth_token'],
])('%s', (path, page, session_cookie) => {
    const query = (state?: string) => `${path}?token=${jwt()}${state ? `&state=${state}` : ''}`

    test('keeps the token when the state matches the cookie', async () => {
        const { cookies } = await respond(page, query(STATE), `login_state=${STATE}`)
        expect(cookies.some(c => c.startsWith(`${session_cookie}=`))).toBe(true)
    })

    test.each([
        ['no state in the link', undefined, `login_state=${STATE}`],
        ['no cookie', STATE, ''],
        ['another browser\'s state', 'zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz', `login_state=${STATE}`],
    ])('refuses a token with %s', async (_name, state, cookie) => {
        let signed_in = false
        try {
            const { cookies } = await respond(page, query(state), cookie)
            signed_in = cookies.some(c => c.startsWith(`${session_cookie}=`))
        } catch {
            signed_in = false
        }
        expect(signed_in).toBe(false)
    })
})

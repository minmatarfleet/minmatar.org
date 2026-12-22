// @vitest-environment node
//
// /friend/logout and /friend/welcome send the guest on. Both used `translatePath` without defining it,
// so they answered with a server error instead.
import { App } from 'astro/app'
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test, vi } from 'vitest'

vi.mock('@helpers/env', async (original) => ({
    ...(await original<object>()),
    get_friend_auth_url: () => 'https://api.minmatar.org/friend',
}))

import LogoutPage from '@/pages/friend/logout.astro'
import WelcomePage from '@/pages/friend/welcome.astro'

async function respond(page: any, path: string) {
    const container = await AstroContainer.create()
    return container.renderToResponse(page, {
        request: new Request(`http://localhost${path}`, { headers: { cookie: 'guest_auth_token=x' } }),
    })
}

describe('friend pages', () => {
    test('signing out clears the guest session and goes to the welcome page', async () => {
        const response = await respond(LogoutPage, '/friend/logout')

        expect(response.status).toBe(302)
        expect(response.headers.get('location')).toMatch(/\/friend\/welcome\/?$/)
        expect([...App.getSetCookieFromResponse(response)].join()).toContain('guest_auth_token=deleted')
    })

    test('a guest who is already signed in skips the welcome page', async () => {
        const response = await respond(WelcomePage, '/friend/welcome')

        expect(response.status).toBe(302)
        expect(response.headers.get('location')).toMatch(/\/friend\/?$/)
    })

    test('a guest agrees to the terms by signing in', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(WelcomePage, { request: new Request('http://localhost/friend/welcome') })

        expect(html).toContain('By continuing you confirm you are 18 or older and agree to the')
        expect(html).toMatch(/<a[^>]*href="\/legal\/terms\/"[^>]*>Terms of Service<\/a>/)
        expect(html).toMatch(/<a[^>]*href="\/legal\/privacy\/"[^>]*>Privacy Policy<\/a>/)
    })
})

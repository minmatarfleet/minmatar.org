// @vitest-environment node
// The sign-in screen and the way back from Discord: why the pilot is signing in, what went wrong, and where
// they land afterwards.
import { App } from 'astro/app'
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const { by_slug, info, characters } = vi.hoisted(() => ({ by_slug: vi.fn(), info: vi.fn(), characters: vi.fn() }))

vi.mock('@helpers/env', async (original) => ({
    ...(await original<object>()),
    get_app_url: (path = '') => `https://my.minmatar.org${path}`,
}))
vi.mock('@helpers/date', () => ({ hours_diff: () => 0, from_now_diff: () => '' }))
vi.mock('@helpers/api.minmatar.org/characters', () => ({ get_characters: characters }))
vi.mock('@helpers/api.minmatar.org/corporations', async (original) => ({
    ...(await original<object>()),
    get_corporation_id_by_slug: by_slug,
    get_corporation_info: info,
}))

import AuthInitPage from '@/pages/redirects/auth_init.astro'
import LoginPage from '@/pages/auth/login.astro'
import CorporationStatus from '@components/blocks/CorporationStatus.astro'
import { applying_to_corporation, corporation_apply_path } from '@helpers/corporations/detail'

const APPLY = '/alliance/corporations/rattini-tribe/apply/'
const AUTO_CONTINUE = 'window.location.replace(AUTH_URL)'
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
    return {
        html: await response.text(),
        location: response.headers.get('location'),
        cookies: [...App.getSetCookieFromResponse(response)],
    }
}
const screen = (query: string, cookie = '') => respond(AuthInitPage, `/redirects/auth_init?${query}`, cookie)
const returning_to = (target: string) => `redirect_url=${encodeURIComponent(target)}`
const saved = (path: string) => `redirect_after_auth=${encodeURIComponent(path)}`
const alert_of = (html: string) => html.match(/role="alert"[^>]*>([^<]*)</)?.[1] ?? ''
const remembered = (cookies: string[]) => {
    const cookie = cookies.find(c => c.startsWith('redirect_after_auth='))
    return cookie ? decodeURIComponent(cookie.split(';')[0].slice('redirect_after_auth='.length)) : null
}

beforeEach(() => {
    by_slug.mockReset().mockResolvedValue({ corporation_id: 98, slug: 'rattini-tribe' })
    info.mockReset().mockResolvedValue({ corporation_id: 98, corporation_name: 'Rattini Tribe' })
    characters.mockReset().mockResolvedValue([])
})

describe('the apply return path', () => {
    test('is the corporation\'s apply page, and reads back as that corporation', () => {
        expect(corporation_apply_path(98, 'Rattini Tribe')).toBe(APPLY)
        expect(applying_to_corporation(APPLY)).toBe('rattini-tribe')
        expect(applying_to_corporation(`${APPLY}#about-you`)).toBe('rattini-tribe')
        // The Apply tab from before it had a page.
        expect(applying_to_corporation('/alliance/corporations/98/?ref=1#apply')).toBe('98')
    })

    test.each([null, '', '/alliance/corporations/rattini-tribe/', '/alliance/corporations/#apply', '/alliance/corporations/apply/', '/fleets/#apply'])(
        '%s is not an application', (path) => expect(applying_to_corporation(path)).toBeNull(),
    )

    test('is where the corporation\'s Apply button returns after sign-in', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(CorporationStatus, {
            props: { corporation: { corporation_id: 98, corporation_name: 'Rattini Tribe', status: 'unauth', active: true } },
        })
        expect(html).toContain(`redirect_url=${encodeURIComponent(APPLY)}`)
    })
})

describe('/redirects/auth_init', () => {
    test('names the corporation the pilot is applying to, and remembers the application', async () => {
        const { html, cookies } = await screen(returning_to(APPLY))
        expect(html).toContain('Sign in to apply to Rattini Tribe')
        expect(remembered(cookies)).toBe(APPLY)
    })

    test('looks up no corporation for any other page', async () => {
        const { html } = await screen(returning_to('/alliance/corporations/rattini-tribe/'))
        expect(html).not.toContain('Sign in to apply')
        expect(info).not.toHaveBeenCalled()
    })

    test.each([
        ['is unknown', () => by_slug.mockResolvedValue(null)],
        ['can\'t be read', () => info.mockRejectedValue(new Error('down'))],
    ])('still signs in when the corporation %s', async (_name, arrange) => {
        arrange()
        const { html } = await screen(returning_to(APPLY))
        expect(html).not.toContain('Sign in to apply')
        expect(html).toContain('Continue with Discord')
    })

    test('sends pilots who accepted before straight on, but never after a failure', async () => {
        expect((await screen(returning_to('/fleets/'))).html).toContain(AUTO_CONTINUE)
        const failed = await screen('failed=DENIED&id=abc123')
        expect(failed.html).not.toContain(AUTO_CONTINUE)
        expect(alert_of(failed.html)).toBe('Discord didn’t sign you in. Try again.')
        expect(alert_of(failed.html)).not.toContain('abc123')
    })

    test('a failed sign-in still names the corporation and keeps the application', async () => {
        const { html, cookies } = await screen('failed=DENIED', saved(APPLY))
        expect(html).toContain('Sign in to apply to Rattini Tribe')
        expect(remembered(cookies)).toBe(APPLY)
    })

    test('the sign-in link in the menu here keeps the page the pilot came from', async () => {
        const { html, cookies } = await screen(returning_to('/redirects/auth_init?failed=DENIED'), saved(APPLY))
        expect(html).toContain('Sign in to apply to Rattini Tribe')
        expect(cookies.some(c => c.includes('auth_init'))).toBe(false)
    })

    test('a fault gives its error ID, and nothing else from the link', async () => {
        expect((await screen('failed=EXCHG_CODE&id=abc123')).html).toContain('Please quote error ID abc123')
        const { html } = await screen(`failed=${encodeURIComponent('<b>evil</b>')}&id=${encodeURIComponent('<i>x')}`)
        expect(html).toMatch(/role="alert"[^>]*>Discord didn’t sign you in\. Try again\.</)
    })
})

describe('/auth/login', () => {
    test('a sign-in to apply lands back on the application', async () => {
        const { location } = await respond(LoginPage, `/auth/login?token=${jwt()}&state=${STATE}`, `login_state=${STATE}; ${saved(APPLY)}`)
        expect(location).toBe(APPLY)
    })

    test('Discord\'s refusal goes back to the sign-in screen and keeps the return page', async () => {
        const { location, cookies } = await respond(LoginPage, '/auth/login?error=DENIED&id=abc123', saved(APPLY))
        expect(location).toMatch(/^\/redirects\/auth_init\/?\?failed=DENIED&id=abc123$/)
        expect(cookies.some(c => c.startsWith('redirect_after_auth='))).toBe(false)
    })

    test.each([
        ['no token', '/auth/login', ''],
        ['another browser\'s state', `/auth/login?token=${jwt()}&state=${STATE}`, ''],
        ['an unreadable token', `/auth/login?token=junk&state=${STATE}`, `login_state=${STATE}`],
    ])('%s goes back to the sign-in screen, signed out', async (_name, url, cookie) => {
        const { location, cookies } = await respond(LoginPage, url, cookie)
        expect(location).toContain('/redirects/auth_init')
        expect(location).toContain('failed=')
        expect(cookies.some(c => c.startsWith('auth_token='))).toBe(false)
    })

    test('a token the API refuses goes back to the sign-in screen, signed out', async () => {
        characters.mockRejectedValue(new Error('401'))
        const { location, cookies } = await respond(LoginPage, `/auth/login?token=${jwt()}&state=${STATE}`, `login_state=${STATE}`)
        expect(location).toContain('failed=TOKEN')
        expect(cookies.some(c => c.startsWith('auth_token='))).toBe(false)
    })
})

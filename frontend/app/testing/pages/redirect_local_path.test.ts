// @vitest-environment node
//
// /redirect?route= and /auth/logout?redirect= send the browser on with `window.location.href`, a full
// page load, and /redirects/add_character_init?redirect= names where the EVE sign-in returns to. The
// target comes from the URL, so it is text anyone can put in a link. Each page goes to a path on this
// site and nowhere else.
import { App } from 'astro/app'
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test, vi } from 'vitest'

// The build's API and site addresses are not set under vitest.
vi.mock('@helpers/env', async (original) => ({
    ...(await original<object>()),
    get_public_api_url: () => 'https://api.minmatar.org',
    get_app_url: (path = '') => `https://my.minmatar.org${path}`,
}))

import RedirectPage from '@/pages/redirect.astro'
import LogoutPage from '@/pages/auth/logout.astro'
import AddCharacterInitPage from '@/pages/redirects/add_character_init.astro'
import AuthInitPage from '@/pages/redirects/auth_init.astro'
import AddPrimaryInitPage from '@/pages/redirects/add_primary_character_init.astro'
import AddPrimaryPage from '@/pages/redirects/add_primary_character.astro'
import AddCeoTokenInitPage from '@/pages/redirects/add_ceo_token_init.astro'

const SITE = 'https://my.minmatar.org'
const SESSION_COOKIES = ['auth_token', 'avatar', 'primary_pilot', 'subscription_id']

async function respond(page: any, url: string) {
    const container = await AstroContainer.create()
    return container.renderToResponse(page, {
        request: new Request(`http://localhost${url}`, { headers: { cookie: 'auth_token=x; avatar=y' } }),
    })
}

async function render(page: any, url: string) {
    const response = await respond(page, url)
    return { html: await response.text(), cookies: [...App.getSetCookieFromResponse(response)] }
}

/** The inline script, from the assignment to its closing tag. */
function script_of(html: string) {
    const start = html.indexOf('const redirect')
    expect(start, 'no redirect script in the page').toBeGreaterThanOrEqual(0)
    return html.slice(start, html.toLowerCase().indexOf('</script', start))
}

/** The string the browser assigns to `window.location.href`. */
function target_of(html: string): string {
    const literal = script_of(html).match(/^const redirect = ("(?:[^"\\\n]|\\.)*")/)
    expect(literal, `no quoted target in: ${script_of(html).slice(0, 120)}`).not.toBeNull()
    return JSON.parse(literal![1])
}

/** The target, once it is shown to be a path of this site inside an intact script block. */
function site_target(html: string, label: string) {
    const target = target_of(html)

    expect(target.startsWith('/'), label).toBe(true)
    expect(target.startsWith('//'), label).toBe(false)
    expect(target, label).not.toMatch(/[<>"\\\u0000-\u001f\u007f]/)
    expect(new URL(target, `${SITE}/redirect`).origin, label).toBe(SITE)

    expect(script_of(html), label).not.toMatch(/<script|<!--|-->/i)
    expect(html.match(/<\/script/gi), label).toHaveLength(1)
    return target
}

const cookies_kept = (cookies: string[]) =>
    SESSION_COOKIES.filter((name) => !cookies.some((cookie) => cookie.startsWith(`${name}=deleted`)))

/** What both pages do with their target. */
function target_tests(page: any, path: string, param: string) {
    const raw = (query: string) => render(page, `${path}${query}`)
    const go = (target: string) => raw(`?${param}=${encodeURIComponent(target)}`)

    test('a path on this site is kept', async () => {
        expect(site_target((await go('/posts/new')).html, 'path')).toBe('/posts/new')
        expect(site_target((await go('/posts/12?tab=edit#body')).html, 'query')).toBe('/posts/12?tab=edit#body')
        expect(site_target((await go('/es/posts/new')).html, 'language')).toBe('/es/posts/new')
    })

    test('no target goes home', async () => {
        for (const query of ['', '?', `?${param}`, `?${param}=`])
            expect(site_target((await raw(query)).html, query)).toBe('/')
    })

    test('a javascript: URL goes home instead', async () => {
        for (const target of ["javascript:document.title='x'", 'JAVASCRIPT:alert(1)', 'java\tscript:alert(1)', '\u0000javascript:alert(1)']) {
            const { html } = await go(target)

            expect(html.toLowerCase(), target).not.toContain('javascript:')
            expect(site_target(html, target)).toBe('/')
        }
    })

    test('another scheme goes home instead', async () => {
        for (const target of ['vbscript:msgbox(1)', 'data:text/html,<script>alert(1)</script>', 'https://evil.example/', 'HTTP://evil.example/']) {
            const { html } = await go(target)

            expect(html, target).not.toContain('evil.example')
            expect(site_target(html, target)).toBe('/')
        }
    })

    test('another site goes home instead', async () => {
        const targets = [
            '//evil.example/',
            '///evil.example',
            '/\\evil.example/',
            '/\\\\evil.example',
            // A browser drops tabs and line breaks before it reads a URL, and resolves "." and ".." away.
            '/\t/evil.example/',
            '/\r\n/evil.example',
            ' //evil.example',
            '/.//evil.example/',
            '/..//evil.example',
            '/%2e%2e//evil.example',
        ]

        for (const target of targets) {
            const { html } = await go(target)

            expect(html, target).not.toContain('evil.example')
            expect(site_target(html, target)).toBe('/')
        }
    })

    test('a relative path goes home instead', async () => {
        for (const target of ['posts/new', '../posts', '?x=1', '#x', '   '])
            expect(site_target((await go(target)).html, target)).toBe('/')
    })

    test('a target is decoded once', async () => {
        // "%2F%2Fevil.example" as text is not a path.
        expect(site_target((await raw(`?${param}=%252F%252Fevil.example`)).html, 'twice')).toBe('/')
        // An encoded slash stays encoded, so it is part of a path on this site.
        expect(site_target((await raw(`?${param}=%2F%252F%2Fevil.example`)).html, 'encoded slash')).toBe('/%2F/evil.example')
    })

    test('a second copy of the parameter adds no second target', async () => {
        const { html } = await raw(`?${param}=/posts&${param}=//evil.example`)

        expect(html).not.toContain('evil.example')
        expect(site_target(html, 'doubled')).toBe('/posts')
    })

    test('a redirect page as the target is kept as a path on this site', async () => {
        const nested = '/redirect?route=//evil.example'

        expect(site_target((await go(nested)).html, nested)).toBe(nested)
    })

    test('markup in the target cannot close the script block', async () => {
        const targets = [
            '/x</SCRIPT><b id=injected>x</b>',
            '/x</script >',
            '/x</script\n>',
            '/x?a=</ScRiPt><script>alert(1)</script>',
            '/x#</script><img src=x onerror=alert(1)>',
            '/x<!--<script>',
            '/x#-->',
            '/' + '</script>'.repeat(500),
        ]

        for (const target of targets) {
            const { html } = await go(target)

            site_target(html, target)
            expect(html, target).not.toContain('<b id=injected>')
            expect(html, target).not.toContain('alert(1)<')
        }
    })

    test('quotes, backslashes and line separators cannot end the script string', async () => {
        for (const target of ['/x";alert(1);//', '/x\\";alert(1);//', "/x';alert(1);//", '/x`${alert(1)}`', '/x\u2028alert(1)', '/x\u2029alert(1)', '/x\\'])
            site_target((await go(target)).html, target)
    })
}

describe('/redirect', () => {
    target_tests(RedirectPage, '/redirect', 'route')

    test('does not read the parameter of /auth/logout', async () => {
        expect(target_of((await render(RedirectPage, '/redirect?redirect=/posts')).html)).toBe('/')
    })
})

describe('/auth/logout', () => {
    target_tests(LogoutPage, '/auth/logout', 'redirect')

    test('does not read the parameter of /redirect', async () => {
        expect(target_of((await render(LogoutPage, '/auth/logout?route=/posts')).html)).toBe('/')
    })

    test('the re-login trip from the account page is kept', async () => {
        const { html } = await render(LogoutPage, '/auth/logout?redirect=/redirects/auth_init')

        expect(target_of(html)).toBe('/redirects/auth_init')
    })

    test('still signs the pilot out, whatever the target', async () => {
        const queries = [
            '',
            '?redirect=',
            '?redirect=/redirects/auth_init',
            '?redirect=//evil.example',
            '?redirect=https://evil.example',
            '?redirect=javascript:alert(1)',
            `?redirect=${encodeURIComponent('/x</script>')}`,
            '?redirect=%00',
            '?redirect=/a&redirect=//evil.example',
        ]

        for (const query of queries) {
            const { cookies, html } = await render(LogoutPage, `/auth/logout${query}`)

            expect(cookies_kept(cookies), query).toEqual([])
            site_target(html, query)
        }
    })
})

describe('/redirects/add_character_init', () => {
    /** Where the EVE sign-in is told to send the pilot back to. */
    async function return_url(target: string | null) {
        const query = target === null ? '' : `?redirect=${encodeURIComponent(target)}`
        const response = await respond(AddCharacterInitPage, `/redirects/add_character_init${query}`)

        expect(response.status).toBe(302)
        return new URL(response.headers.get('location')!).searchParams.get('redirect_url')
    }

    test('a path on this site goes round the sign-in trip', async () => {
        expect(await return_url('/account')).toBe(`${SITE}/account`)
        expect(await return_url('/alliance/corporations/list/')).toBe(`${SITE}/alliance/corporations/list/`)
    })

    test('anything else returns to the account page', async () => {
        for (const target of [null, '', 'account', 'https://evil.example/', '//evil.example/', '/\\evil.example/', '/.//evil.example/'])
            expect(await return_url(target), String(target)).toBe(`${SITE}/account`)
    })
})

const OFF_SITE = ['https://evil.example/', '//evil.example/', '/\\evil.example/', '/.//evil.example/', 'javascript:alert(1)']

/** The value a response sets for `name`, or null when it sets none. */
function cookie_value(cookies: string[], name: string): string | null {
    const cookie = cookies.find((c) => c.startsWith(`${name}=`))
    return cookie ? decodeURIComponent(cookie.slice(name.length + 1).split(';')[0]) : null
}

async function location_from(page: any, url: string, cookie = '') {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(page, {
        request: new Request(`http://localhost${url}`, { headers: { cookie } }),
    })
    expect(response.status).toBe(302)
    return response.headers.get('location')!
}

describe('/redirects/add_character_init (query)', () => {
    test('a target with its own query stays inside redirect_url', async () => {
        const target = '/account?x=1&scope_groups=director&account_user_id=1&token_type=Director'
        const location = new URL(await location_from(AddCharacterInitPage, `/redirects/add_character_init?redirect=${encodeURIComponent(target)}`))

        expect(location.searchParams.get('redirect_url')).toBe(`${SITE}${target}`)
        expect(location.searchParams.getAll('token_type')).toEqual(['Basic'])
        expect(location.searchParams.getAll('scope_groups').join(',')).not.toContain('director')
        expect(location.searchParams.getAll('account_user_id')).not.toContain('1')
    })
})

describe('/redirects/auth_init', () => {
    const saved = async (target: string) =>
        cookie_value((await render(AuthInitPage, `/redirects/auth_init?redirect_url=${encodeURIComponent(target)}`)).cookies, 'redirect_after_auth')

    test('a page of this site is remembered for after sign-in', async () => {
        expect(await saved(`${SITE}/fleets/upcoming`)).toBe('/fleets/upcoming')
        expect(await saved('/account')).toBe('/account')
    })

    test('anywhere else is not remembered', async () => {
        for (const target of OFF_SITE)
            expect(await saved(target), target).toBeNull()
    })
})

describe('/redirects/add_primary_character_init and /redirects/add_primary_character', () => {
    test('a page of this site is remembered, and the return goes there', async () => {
        const { cookies } = await render(AddPrimaryInitPage, `/redirects/add_primary_character_init?redirect=${encodeURIComponent(`${SITE}/account`)}`)
        expect(cookie_value(cookies, 'redirect_after_add_primary_pilot')).toBe('/account')

        expect(await location_from(AddPrimaryPage, '/redirects/add_primary_character', 'redirect_after_add_primary_pilot=%2Fposts')).toBe('/posts')
    })

    test('anywhere else is not remembered, and an outside cookie returns to the account page', async () => {
        for (const target of OFF_SITE) {
            const { cookies } = await render(AddPrimaryInitPage, `/redirects/add_primary_character_init?redirect=${encodeURIComponent(target)}`)
            expect(cookie_value(cookies, 'redirect_after_add_primary_pilot'), target).toBeNull()

            const location = await location_from(AddPrimaryPage, '/redirects/add_primary_character', `redirect_after_add_primary_pilot=${encodeURIComponent(target)}`)
            expect(location, target).toBe('/account/')
        }
    })
})

describe('/redirects/add_ceo_token_init', () => {
    const return_url = async (target: string) =>
        new URL(await location_from(AddCeoTokenInitPage, `/redirects/add_ceo_token_init?redirect=${encodeURIComponent(target)}`))
            .searchParams.get('redirect_url')

    test('the corporation page goes round the trip, hash included', async () => {
        expect(await return_url(`${SITE}/alliance/corporations/fl33t/#projects`)).toBe(`${SITE}/alliance/corporations/fl33t/#projects`)
    })

    test('anywhere else returns to the account page', async () => {
        for (const target of OFF_SITE)
            expect(await return_url(target), target).toBe(`${SITE}/account`)
    })
})

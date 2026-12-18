// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// The "Your tokens need updating" dialog: which characters it lists, where Fix
// sends the pilot, the done state after the last Fix, and when it stays away.
import { App } from 'astro/app'
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Partial from '@/pages/partials/token_fix_component.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 7, username: 'pilot', is_superuser: false }).encode()}`

const pilot = (over: Record<string, unknown>) => ({
    character_id: 1,
    character_name: 'Pilot',
    is_primary: false,
    token_status: 'ACTIVE',
    flags: [],
    ...over,
})

let characters: unknown[] | null = []

beforeEach(() => {
    characters = []
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        if (path === '/api/eveonline/characters/summary')
            return characters
                ? new Response(JSON.stringify({ characters }), { status: 200 })
                : new Response(JSON.stringify({ detail: 'down' }), { status: 502 })
        return new Response('{}', { status: 404 })
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(query = '?path=%2Ffleets%2Fupcoming%2F', cookie = AUTH) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Partial, {
        request: new Request(`http://localhost:4321/partials/token_fix_component/${query}`, { headers: { cookie } }),
    })
    return { response, html: await response.text(), cookies: [...App.getSetCookieFromResponse(response)].join('\n') }
}

describe('token fix dialog', () => {
    test('lists expired and outdated characters, main first, each with its own Fix', async () => {
        characters = [
            pilot({ character_id: 3, character_name: 'Zeta Alt', flags: ['SCOPES_OUTDATED'] }),
            pilot({ character_id: 2, character_name: 'Fine Alt' }),
            pilot({ character_id: 1, character_name: 'Main Pilot', is_primary: true, token_status: 'SUSPENDED' }),
        ]
        const { html } = await render()

        expect(html).toContain('show_persistent_modal')
        expect(html).toContain('Your tokens need updating')
        expect(html).toContain('Please fix the following tokens before you lose access to our website.')
        const ids = [...html.matchAll(/data-character-id="(\d+)"/g)].map((m) => m[1])
        expect(ids).toEqual(['1', '3'])
        expect(html).toContain('we must delete your account')
        expect(html).toContain('does not have the correct permissions')
        expect(html).not.toContain('Fine Alt')
        expect(html.match(/aria-label="Fix /g)?.length).toBe(2)
    })

    test('Fix goes to EVE for that character and comes back to the same page', async () => {
        characters = [pilot({ character_id: 42, character_name: 'Main Pilot', is_primary: true, token_status: 'SUSPENDED' })]
        const { html } = await render()

        expect(html).toMatch(/\/api\/eveonline\/characters\/add\?redirect_url=[^"]*\/fleets\/upcoming\/\?token_fix=1(&amp;|&#38;)account_user_id=7(&amp;|&#38;)character_id=42/)
    })

    test('recommends 2FA, and hides it once the pilot says they have it', async () => {
        characters = [pilot({ token_status: 'SUSPENDED' })]
        const { html } = await render()

        expect(html).toContain('Turn on 2FA for your EVE accounts')
        expect(html).toContain('https://support.eveonline.com/hc/en-us/articles/203465601-Authenticator')
        expect(html).toContain(`$persist(false).as('token_fix_has_2fa')`)
        expect(html).toContain('x-model="has_2fa"')
    })

    test('any close snoozes it for a day', async () => {
        characters = [pilot({ flags: ['SCOPES_OUTDATED'] })]
        const { html } = await render()

        expect(html).toContain('token_fix_snoozed=1; max-age=86400; path=/')
        expect(html).toContain('persistent-modal-action="cancel"')
        expect(html).toContain('Remind me tomorrow')
    })

    test('nothing to fix renders nothing and skips the check for an hour', async () => {
        characters = [pilot({})]
        const { cookies, html } = await render()

        expect(html).not.toContain('show_persistent_modal')
        expect(cookies).toMatch(/token_fix_ok=1; Max-Age=3600; Path=\//)
    })

    test('after the last Fix it says all tokens are fixed', async () => {
        characters = [pilot({})]
        const { cookies, html } = await render('?path=%2Faccount%2F&fixed=1')

        expect(html).toContain('show_persistent_modal')
        expect(html).toContain('All tokens fixed')
        expect(html).toContain('data-token-fix="done"')
        expect(html).not.toContain('data-character-id')
        expect(cookies).not.toContain('token_fix_ok')
    })

    test('a path from elsewhere falls back to the home page', async () => {
        characters = [pilot({ character_id: 5, token_status: 'SUSPENDED' })]
        const { html } = await render('?path=https%3A%2F%2Fevil.example%2F')

        expect(html).not.toContain('evil.example')
        expect(html).toMatch(/redirect_url=[^"]*\/\?token_fix=1/)
    })

    test('a failed fetch or a signed-out request renders nothing', async () => {
        characters = null
        expect((await render()).html).not.toContain('show_persistent_modal')

        characters = [pilot({ token_status: 'SUSPENDED' })]
        expect((await render(undefined, '')).html).not.toContain('show_persistent_modal')
    })
})

// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the pages read auth_token from it.)
//
// /account/ and /industry/industrialists/ show the `?error=` code from an SSO redirect in a toast.
// An untranslated code went into set:html as it came, so markup in the URL reached the page.
// Only our own words are shown now, as text.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

vi.mock('@helpers/fetching/characters', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/characters')>()),
    get_account_characters: async () => ({ characters: [] }),
    get_characters_summary_sorted: async () => ({ characters: [] }),
}))

vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] }),
    can: () => true,
}))

import { useTranslations } from '@i18n/utils'
import { query_error_html } from '@helpers/i18n'
import AccountPage from '@/pages/account.astro'
import IndustrialistsPage from '@/pages/industry/industrialists.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`
const MARKUP = '<b class="injected">x</b>'

beforeEach(() => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404 })))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(page: any, path: string, error: string) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(page, {
        request: new Request(`http://localhost${path}?error=${encodeURIComponent(error)}`, { headers: { cookie: AUTH } }),
    })
    return response.text()
}

async function expect_own_words(page: any, path: string) {
    const html = await render(page, path, MARKUP)

    // Encoded in the address a login comes back to, never as words.
    expect(html).not.toMatch(/class=("|&quot;|&#34;|\\")injected/)
    expect(html).toMatch(/The character wasn(&#39;|')t added/)
}

async function expect_translated(page: any, path: string) {
    const html = await render(page, path, 'wrong_discord_account')

    expect(html).toContain('You authorized Discord as a different Minmatar account')
}

test('account page does not show an error code it has no words for', () => expect_own_words(AccountPage, '/account/'))

test('industrialists page does not show an error code it has no words for', () =>
    expect_own_words(IndustrialistsPage, '/industry/industrialists/'))

test('account page still renders a translated error code as its message', () =>
    expect_translated(AccountPage, '/account/'))

test('industrialists page still renders a translated error code as its message', () =>
    expect_translated(IndustrialistsPage, '/industry/industrialists/'))

test('query_error_html returns only translations, never the code', () => {
    const t = useTranslations('en')

    expect(query_error_html(t, null)).toBeNull()
    expect(query_error_html(t, '')).toBeNull()
    expect(query_error_html(t, MARKUP)).toBeNull()
    expect(query_error_html(t, 'DENIED')).toBeNull()
    // Inherited object properties are not translations.
    expect(query_error_html(t, 'constructor')).toBeNull()
    expect(query_error_html(t, 'wrong_discord_account')).toContain('You authorized Discord')
})

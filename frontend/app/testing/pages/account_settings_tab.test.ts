// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// The account page's Settings tab (SettingsLayout) and the partial its sections load.
// On phones the page actions become the sticky bottom bar, and on /account/
// that bar was "Logout" (#3418): logout sits in Settings, Sign-in and access.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const gate = vi.hoisted(() => ({ open: [] as string[] }))

vi.mock('@helpers/fetching/characters', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/characters')>()),
    get_account_characters: async () => ({ characters: [] }),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] }),
    can: (_gates: unknown, key: string) => gate.open.includes(key),
}))

import Page from '@/pages/account.astro'
import Section from '@/pages/partials/account_settings_component.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`
const FEATURES = [
    { feature: 'fleets', types: [] },
    { feature: 'tribes', types: [] },
]
let preferences_down = false

beforeEach(() => {
    gate.open = []
    preferences_down = false
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        if (path.endsWith('/notifications/preferences')) {
            if (preferences_down) throw new TypeError('fetch failed')
            return new Response(JSON.stringify(FEATURES))
        }
        return new Response('{}', { status: 404 })
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, path: string, cookie = AUTH) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`http://localhost${path}`, { headers: { cookie } }),
    })
}

const page = async (query = '') => (await render(Page, `/account/${query}`)).text()
const section = async (name: string) => (await render(Section, `/partials/account_settings_component/?section=${name}`)).text()
const tabs = (html: string) => [...html.matchAll(/id="account-tab-([a-z]+)"/g)].map((match) => match[1])
const sections = (html: string) => [...html.matchAll(/data-section="([a-z]+)"/g)].map((match) => match[1])

test('the settings tabs are one Settings tab, spelled out, at the end', async () => {
    const html = await page()

    expect(tabs(html)).toEqual(['characters', 'achievements', 'training', 'referrals', 'settings'])
    expect(html).toMatch(/id="account-tab-settings"[^>]*>\s*Settings\s*</)
    expect(sections(html)).toEqual(['notifications', 'display', 'discord', 'access'])
})

test('AI assistants is listed only for pilots who can use it', async () => {
    gate.open = ['agent.mcp.use']

    expect(sections(await page())).toEqual(['notifications', 'display', 'discord', 'assistants', 'access'])
})

test('?section= opens that section, and an unknown one the first', async () => {
    const current = (html: string) => html.match(/<a[^>]*aria-current="page"[^>]*data-section="([a-z]+)"/)?.[1]

    expect(current(await page('?section=discord'))).toBe('discord')
    expect(current(await page('?section=nope'))).toBe('notifications')
})

test('logout is in Sign-in and access, not the page actions', async () => {
    expect(await page()).not.toContain('/auth/logout/')

    const html = await section('access')
    expect(html.match(/href="\/auth\/logout\/"/g)?.length).toBe(1)
    expect(html).toContain('Sign out of this browser.')
    expect(html).toContain('Delete your account')
})

test('notifications are grouped by feature; push alerts only with the gate', async () => {
    const html = await section('notifications')
    expect(html).toMatch(/<h3[^>]*>fleets<\/h3>/)
    expect(html).toMatch(/<h3[^>]*>tribes<\/h3>/)
    expect(html).not.toContain('This browser')

    gate.open = ['notifications.push#strict']
    expect(await section('notifications')).toContain('This browser')
})

test('failed notification preferences offer a retry', async () => {
    preferences_down = true

    expect(await section('notifications')).toMatch(/hx-get="\/partials\/account_settings_component\/\?section=notifications&(amp;|#38;)?delay=/)
})

test('the section partial refuses signed-out visitors and unknown sections', async () => {
    expect((await render(Section, '/partials/account_settings_component/?section=access', '')).status).toBe(403)
    expect((await render(Section, '/partials/account_settings_component/?section=nope')).status).toBe(404)
})

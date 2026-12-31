// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// The account page's Achievements tab, a pilot's page and the window a
// deployment stamp opens, with the API answering, refusing and down.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import { deployment_detail, veteran } from '../../rust/fixtures/features/achievements'

vi.mock('@helpers/fetching/characters', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/characters')>()),
    get_account_characters: async () => ({ characters: [] }),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] }),
    can: () => false,
}))

import Account from '@/pages/account.astro'
import SheetsPartial from '@/pages/partials/achievements_component.astro'
import PilotPage from '@/pages/alliance/pilots/[character_id].astro'
import DeploymentPartial from '@/pages/partials/pilot_deployment_component.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'pilot', is_superuser: false }).encode()}`
let status = 200

beforeEach(() => {
    status = 200
    for (const level of ['log', 'warn', 'error'] as const) vi.spyOn(console, level).mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        if (!path.includes('/api/achievements/')) return new Response('{}', { status: 404 })
        if (status === 0) throw new TypeError('fetch failed')
        if (status !== 200) return new Response('{"detail": "no"}', { status })
        return new Response(JSON.stringify(path.includes('/deployments/') ? deployment_detail : veteran))
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, path: string, { cookie = AUTH, params = {} } = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        params,
        request: new Request(`http://localhost${path}`, { headers: { cookie } }),
    })
}
const pilot = (options = {}, id = '123456') => render(PilotPage, `/alliance/pilots/${id}/`, { params: { character_id: id }, ...options })
const WINDOW = '/partials/pilot_deployment_component/?character_id=123456&deployment=siege-of-auga'

test('the account page shows the stamps in their tab only', async () => {
    const html = await (await render(Account, '/account/')).text()

    const [before, tab] = html.split('id="account-panel-achievements"')

    expect(before).toContain('id="account-panel-characters"')
    expect(before).not.toContain('/images/achievements/')
    expect(before).not.toContain('pilot-masthead')
    expect(tab).toContain('/images/achievements/deployment-siege-of-auga-gold.webp')
})

test('the account page still opens when the stamps fail, and offers a retry', async () => {
    status = 0
    const response = await render(Account, '/account/')

    expect(response.status).toBe(200)
    expect(await response.text()).toMatch(/hx-get="\/partials\/achievements_component\/\?delay=/)
})

test('the retry shows the sheets, and refuses signed-out visitors', async () => {
    expect(await (await render(SheetsPartial, '/partials/achievements_component/')).text()).toContain('Fleet roles')
    expect((await render(SheetsPartial, '/partials/achievements_component/', { cookie: '' })).status).toBe(403)
})

test('a pilot\'s page has their corporation, not when they joined', async () => {
    const html = await (await pilot()).text()

    expect(html).toContain('Cinder Vanguard')
    expect(html).not.toContain('Flying with us since')
    expect(html).toContain('character_id=123456&amp;deployment=siege-of-auga')
})

test('a pilot\'s page that failed retries that pilot, not your own', async () => {
    status = 0
    expect(await (await pilot()).text()).toMatch(/hx-get="\/partials\/achievements_component\/\?character_id=123456&(amp;|#38;)?delay=/)
    status = 404
    expect((await render(SheetsPartial, '/partials/achievements_component/?character_id=5')).status).toBe(404)
})

test('a pilot\'s page: sign-in, no access, an alt, a bad address', async () => {
    expect((await pilot({ cookie: '' })).status).toBe(302)
    status = 403
    expect((await pilot()).status).toBe(403)
    status = 404
    expect((await pilot()).status).toBe(404)
    status = 200
    expect((await pilot({}, 'abc')).status).toBe(404)
})

test('the deployment window marks the pilot and links the others', async () => {
    const html = await (await render(DeploymentPartial, WINDOW)).text()

    expect(html).toContain('of 7 days')
    expect(html).toContain('href="/alliance/pilots/123455/"')
    expect(html).toContain('href="/campaigns/auga/"')
})

test('the deployment window: signed out, no access, unknown, API down', async () => {
    expect((await render(DeploymentPartial, WINDOW, { cookie: '' })).status).toBe(403)
    expect((await render(DeploymentPartial, '/partials/pilot_deployment_component/?character_id=123456')).status).toBe(404)
    status = 403
    expect((await render(DeploymentPartial, WINDOW)).status).toBe(403)
    status = 404
    expect((await render(DeploymentPartial, WINDOW)).status).toBe(404)
    status = 0
    expect(await (await render(DeploymentPartial, WINDOW)).text()).toMatch(/hx-get="\/partials\/pilot_deployment_component\/\?character_id=123456&(amp;|#38;)?deployment=siege-of-auga/)
})

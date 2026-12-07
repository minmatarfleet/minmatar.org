// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// The application page a Discord thread links to follows the API, not the
// staff-only applications.manage gate: the corp's CEO, directors and
// recruiters review their own applicants (#3453). The corporation name comes
// from the backend, so an ESI outage doesn't hide the application.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const get_application_by_id = vi.fn()
vi.mock('@helpers/fetching/applications', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/applications')>()),
    get_application_by_id: (...args: unknown[]) => get_application_by_id(...args),
}))
const get_corporation_by_id = vi.fn()
vi.mock('@helpers/api.minmatar.org/corporations', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/corporations')>()),
    get_corporation_by_id: (...args: unknown[]) => get_corporation_by_id(...args),
}))
const get_esi_corporation = vi.fn()
vi.mock('@helpers/api.eveonline/corporations', async (original) => ({
    ...(await original<typeof import('@helpers/api.eveonline/corporations')>()),
    get_corporation_by_id: (...args: unknown[]) => get_esi_corporation(...args),
}))
vi.mock('@helpers/api.minmatar.org/exits', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/exits')>()),
    get_application_history: async () => null,
}))

import Page from '@/pages/alliance/corporations/application/[corporation_id]/[application_id].astro'
import Partial from '@/pages/partials/corporation_application_component.astro'

// A CEO: no staff permission, so the applications.manage gate is closed.
const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'ceo' }).encode()}`

const APPLICATION = {
    id: 7,
    applied_corporation: 98000001,
    status: 'pending',
    character_id: 2001,
    character_name: 'Rat Applicant',
    corporation_id: 1000,
    corporation_name: 'NPC Corp',
    description: 'Please have me.',
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    alts: [],
}

const api_error = (status: number) => new Error(`HTTP error! Status — ${status}`, { cause: status })

beforeEach(() => {
    get_application_by_id.mockReset()
    get_corporation_by_id.mockReset()
    get_esi_corporation.mockReset()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render_page(component = Page, url = 'http://localhost/alliance/corporations/application/98000001/7/') {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        params: { corporation_id: '98000001', application_id: '7' },
        request: new Request(url, { headers: { cookie: AUTH } }),
    })
}

test('a reviewer the API admits sees the application without the staff gate', async () => {
    get_application_by_id.mockResolvedValue(APPLICATION)
    get_corporation_by_id.mockResolvedValue({ corporation_id: 98000001, corporation_name: 'Rattini Tribe' })

    const response = await render_page()
    const html = await response.text()

    expect(response.status).toBe(200)
    expect(html).toContain('Rat Applicant')
    expect(html).toContain('Rattini Tribe')
    // The all-corps queue stays staff only, so its button is hidden.
    expect(html).not.toContain('href="/alliance/corporations/applications/"')
})

test("the API's 403 is the page's 403", async () => {
    get_application_by_id.mockRejectedValue(api_error(403))

    const response = await render_page()

    expect(response.status).toBe(403)
})

test("the API's 404 is the page's 404", async () => {
    get_application_by_id.mockRejectedValue(api_error(404))

    const response = await render_page()

    expect(response.status).toBe(404)
})

test('ESI or a failed corporation lookup does not hide the application', async () => {
    get_application_by_id.mockResolvedValue(APPLICATION)
    get_corporation_by_id.mockRejectedValue(api_error(502))
    get_esi_corporation.mockRejectedValue(new Error('ESI downtime'))

    const response = await render_page()
    const html = await response.text()

    expect(response.status).toBe(200)
    expect(html).toContain('Rat Applicant')
    expect(html).toContain('Please have me.')
})

test('the application partial follows the API too', async () => {
    get_application_by_id.mockResolvedValue(APPLICATION)
    const partial_url = `http://localhost/partials/corporation_application_component/?corporation=${encodeURIComponent(
        JSON.stringify({ id: 98000001, name: 'Rattini Tribe' }),
    )}&application_id=7`

    const response = await render_page(Partial, partial_url)
    expect(response.status).toBe(200)
    expect(await response.text()).toContain('Rat Applicant')

    get_application_by_id.mockRejectedValue(api_error(403))
    expect((await render_page(Partial, partial_url)).status).toBe(403)
})

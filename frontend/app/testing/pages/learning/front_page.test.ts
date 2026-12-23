// @vitest-environment node
// The Learning Center (#3804): search, most read and categories for everyone, Start here for pilots on trial.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Front from '@/pages/learning/index.astro'
import FleetRoles from '@/pages/learning/fleet-roles/index.astro'
import Guides from '@/pages/learning/guides/index.astro'
import Search from '@/pages/partials/guide_search_component.astro'
import { fleet_role_guides } from '@/data/fleet-roles'
import { START_HERE_CATEGORY } from '@/data/guides/front'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'pilot', is_superuser: false }).encode()
let community_status = 'active'
let features: string[] = []
let progress_status = 200
let requested: string[] = []

beforeEach(() => {
    community_status = 'active'
    features = []
    progress_status = 200
    requested = []
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const { pathname } = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api'))
        requested.push(pathname)
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (pathname === '/api/users/me/gates') return json({ features, legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] })
        if (pathname === '/api/page-progress/mine') return json([], progress_status)
        if (pathname === '/api/users') return json({ user_id: 1, username: 'pilot', community_status, permissions: [] })
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(page: typeof Front, path: string, signed_in = false): Promise<Response> {
    const container = await AstroContainer.create()
    return container.renderToResponse(page, {
        request: new Request(`http://localhost:4321${path}`, signed_in ? { headers: { cookie: `auth_token=${AUTH_TOKEN}` } } : {}),
    })
}
const html_of = async (...args: Parameters<typeof render>) => (await render(...args)).text()

const heading = (html: string, text: string) => new RegExp(`<h[23][^>]*>\\s*${text}\\s*<`).test(html)

test('opens on search, the most read guides and the categories, without a persona question', async () => {
    const html = await html_of(Front, '/learning/')
    expect(html).toContain('role="search"')
    expect(heading(html, 'Most read')).toBe(true)
    expect(heading(html, 'All guides')).toBe(true)
    expect(html).toContain(`/learning/guides/?category=${START_HERE_CATEGORY.toLowerCase()}`)
    expect(heading(html, 'Start here')).toBe(false)
    expect(html).not.toMatch(/Who are you flying as|Change experience/)
    expect(requested.some((path) => path.startsWith('/api/page-progress'))).toBe(false)
})

test('a full member sees no Start here, a pilot on trial does', async () => {
    expect(heading(await html_of(Front, '/learning/', true), 'Start here')).toBe(false)
    community_status = 'trial'
    const html = await html_of(Front, '/learning/', true)
    expect(heading(html, 'Start here')).toBe(true)
    expect(html).not.toContain(`/learning/guides/?category=${START_HERE_CATEGORY.toLowerCase()}`)
})

test('a pilot on trial still gets the guides when their progress can’t be read', async () => {
    community_status = 'trial'
    progress_status = 500
    expect(heading(await html_of(Front, '/learning/', true), 'Start here')).toBe(true)
})

test('a link with a search opens on its results', async () => {
    const html = await html_of(Front, '/learning/?q=thrasher')
    expect(html).toContain('/learning/guides/navy-destroyer-metagame/#thrasher-t1')
    expect(html).toContain('value="thrasher"')
})

test('the search keeps itself in the address', async () => {
    expect((await render(Search, '/partials/guide_search_component/?q=thrasher%20fleet')).headers.get('HX-Replace-Url')).toMatch(/^\/learning\/\?q=thrasher(\+|%20)fleet$/)
    expect((await render(Search, '/partials/guide_search_component/?q=')).headers.get('HX-Replace-Url')).toBe('/learning/')
})

test('no match names what was typed, as text, and shows the most read guides', async () => {
    const html = await html_of(Search, '/partials/guide_search_component/?q=%3Cimg%20src%3Dx%3E%24%26zz')
    expect(html).toMatch(/No guide on “&lt;img src=x&gt;\$&(amp;|#38;)zz” yet/)
    expect(html).not.toContain('<img src=x>')
    expect(heading(html, 'Most read')).toBe(true)
    expect(html).not.toContain('Ask a mentor')
})

test('only pilots who can open Mentors are offered one', async () => {
    features = ['learning.mentors']
    expect(await html_of(Search, '/partials/guide_search_component/?q=zzzz', true)).toContain('Ask a mentor')
    expect(await html_of(Search, '/partials/guide_search_component/?q=thrasher', true)).not.toContain('Ask a mentor')
})

test('Fleet roles goes straight into a card for each role', async () => {
    const html = await html_of(FleetRoles, '/learning/fleet-roles/')
    for (const guide of fleet_role_guides) expect(html).toContain(`href="/learning/guides/${guide.guide_slug}/"`)
    expect(html).not.toContain('Learn a job in our fleets')
})

test('a category link opens the list on that category, and a made-up one on every guide', async () => {
    const shown = (html: string) => [...html.matchAll(/data-category="([^"]+)"([^>]*)/g)].filter(([, , rest]) => !rest.includes('display: none')).map(([, category]) => category)
    const one = shown(await html_of(Guides, `/learning/guides/?category=${START_HERE_CATEGORY.toLowerCase()}`))
    expect(new Set(one)).toEqual(new Set([START_HERE_CATEGORY]))
    expect(new Set(shown(await html_of(Guides, '/learning/guides/?category=%27%2Balert(1)'))).size).toBeGreaterThan(3)
})

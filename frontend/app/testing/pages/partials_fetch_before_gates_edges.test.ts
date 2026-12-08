// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
//
// Edge cases for the fetch-before-gates partials (#3529): failing or slow
// gates, schedule host filters, odd campaign slugs, data that never answers.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import { clear_gates_cache } from '@helpers/gates'
import RefreshPartial from '@/pages/partials/upcoming_fleets_component.astro'
import InitialPartial from '@/pages/partials/upcoming_fleets_initial_component.astro'
import FormUpSelectPartial from '@/pages/partials/fleet_form_up_select_component.astro'
import CharacterErrorsPartial from '@/pages/partials/init_character_error_count_component.astro'
import CampaignOrdersPartial from '@/pages/partials/campaign_orders_component.astro'

const cookie_for = (claims: Record<string, unknown>) => `auth_token=${new jose.UnsecuredJWT(claims).encode()}`
/** Passes every legacy gate through the JWT superuser claim. */
const ALLOWED = cookie_for({ user_id: 1, username: 'fc', is_superuser: true })
/** Signed in, with no permission and no feature. */
const DENIED = cookie_for({ user_id: 2, username: 'pilot', is_superuser: false })

const GATES_PATH = '/api/users/me/gates'
const FLEETS_PATH = '/api/fleets/v3'
const LOCATIONS_PATH = '/api/fleets/v2/locations'
const CHARACTERS_PATH = '/api/eveonline/characters/summary'
const CAMPAIGN_PATH = '/api/campaigns/frontline'
const WEEK_PATH = '/api/campaigns/frontline/week'

const PARTIALS = 'http://localhost:4321/partials'
const REFRESH_URL = `${PARTIALS}/upcoming_fleets_component/`
const INITIAL_URL = `${PARTIALS}/upcoming_fleets_initial_component/`
const FORM_UP_URL = `${PARTIALS}/fleet_form_up_select_component/`
const CHARACTER_ERRORS_URL = `${PARTIALS}/init_character_error_count_component/`
const ORDERS_URL = `${PARTIALS}/campaign_orders_component?slug=frontline`

const fleet = {
    id: 2,
    fleet_commander: 1,
    fleet_commander_character_id: 102,
    fleet_commander_name: 'FC 2',
    start_time: new Date(Date.now() + 2 * 3_600_000).toISOString(),
    status: 'pending',
    type: 'strategic',
    location: 'Amamake - 5 times nearly AT winners',
}

/** Every API path requested, in the order the requests started. */
let requested: string[] = []
/** Paths answered with a 502. */
let failing: Set<string>
/** What GET /api/campaigns/frontline answers. */
let campaign: Record<string, unknown>
/** When set, the gates request stays open until release_gates() is called. */
let hold_gates = false
let release_gates: () => void = () => {}
let gates_answered = false
/** Paths whose request never answers. */
let hanging: Set<string>
/** When set, the gates request answers with this status. */
let gates_status = 200

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

beforeEach(() => {
    requested = []
    failing = new Set()
    campaign = { viewer_ally: false }
    hold_gates = false
    gates_answered = false
    hanging = new Set()
    gates_status = 200
    clear_gates_cache()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        requested.push(path)
        if (path === GATES_PATH) {
            if (hold_gates)
                await new Promise<void>((resolve) => { release_gates = resolve })
            gates_answered = true
            if (gates_status !== 200) return json({ detail: 'gates are down' }, gates_status)
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        }
        if (hanging.has(path)) return new Promise<Response>(() => {})
        if (failing.has(path)) return json({ detail: `${path} is down` }, 502)
        if (path === FLEETS_PATH) return json([fleet])
        if (path === LOCATIONS_PATH) return json([])
        if (path === CHARACTERS_PATH) return json({ characters: [] })
        if (path === CAMPAIGN_PATH) return json(campaign)
        if (path.startsWith('/api/fleets/')) return json([])
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, url: string, cookie = ALLOWED) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(component, { request: new Request(url, { headers: { cookie } }) })
    return { response, html: await response.text() }
}

/**
 * Renders with the gates request held open, and resolves once `path` has
 * been requested. On the old order (gates, then data) it never is, and the
 * test fails here.
 */
async function render_while_gates_load(component: any, url: string, path: string, cookie = ALLOWED) {
    hold_gates = true
    const rendering = render(component, url, cookie)
    await vi.waitFor(() => expect(requested).toContain(path), { timeout: 2000 })
    expect(requested).toContain(GATES_PATH)
    expect(gates_answered).toBe(false)
    release_gates()
    return rendering
}


const count = (path: string) => requested.filter((p) => p === path).length

/** Collects unhandled rejections while `run` executes (reported after the microtask queue drains). */
async function without_unhandled_rejections<T>(run: () => Promise<T>) {
    const rejections: unknown[] = []
    const on_rejection = (reason: unknown) => rejections.push(reason)
    process.on('unhandledRejection', on_rejection)
    try {
        const result = await run()
        await new Promise((resolve) => setTimeout(resolve, 20))
        return { result, rejections }
    } finally {
        process.off('unhandledRejection', on_rejection)
    }
}

const SCHEDULE_PARTIALS: [string, any, string][] = [
    ['schedule refresh', RefreshPartial, REFRESH_URL],
    ['first schedule load', InitialPartial, INITIAL_URL],
]
const GATED_ON_FLEET_DATA_ONLY_AFTER_GATES: [string, any, string, string][] = [
    ['schedule refresh', RefreshPartial, REFRESH_URL, FLEETS_PATH],
    ['first schedule load', InitialPartial, INITIAL_URL, FLEETS_PATH],
    ['form-up select', FormUpSelectPartial, FORM_UP_URL, LOCATIONS_PATH],
]

test.each(GATED_ON_FLEET_DATA_ONLY_AFTER_GATES)('%s: a denied pilot still gets 403 when the gates request fails and the data succeeds', async (_name, component, url) => {
    gates_status = 500
    const { result, rejections } = await without_unhandled_rejections(() => render(component, url, DENIED))

    expect(result.response.status).toBe(403)
    expect(result.html).toBe('')
    expect(rejections).toEqual([])
})

test.each(GATED_ON_FLEET_DATA_ONLY_AFTER_GATES)('%s: a slow gates request and a failing data request leave a denied pilot with 403 and no unhandled rejection', async (_name, component, url, path) => {
    failing.add(path)
    hold_gates = true
    const { result, rejections } = await without_unhandled_rejections(async () => {
        const rendering = render(component, url, DENIED)
        await vi.waitFor(() => expect(requested).toContain(GATES_PATH), { timeout: 2000 })
        await new Promise((resolve) => setTimeout(resolve, 20))
        release_gates()
        return rendering
    })

    expect(result.response.status).toBe(403)
    expect(rejections).toEqual([])
})

test('the schedule refresh answers 500 for an allowed pilot when the gates are slow and the fleets request fails', async () => {
    failing.add(FLEETS_PATH)
    hold_gates = true
    const { result, rejections } = await without_unhandled_rejections(async () => {
        const rendering = render(RefreshPartial, REFRESH_URL)
        await vi.waitFor(() => expect(requested).toContain(FLEETS_PATH), { timeout: 2000 })
        release_gates()
        return rendering
    })

    expect(result.response.status).toBe(500)
    expect(rejections).toEqual([])
})

test.each(SCHEDULE_PARTIALS.flatMap(([name, component, url]) =>
    ['mine', 'tribe', 'alliance', 'garbage', ''].map((host) => [name, host, component, url] as [string, string, any, string])
))('%s with host=%s requests the fleets once and renders', async (_name, host, component, url) => {
    const { response, html } = await render(component, `${url}?host=${host}`)

    expect(response.status).toBe(200)
    // 'mine' and 'tribe' narrow the list; the fixture fleet is neither the pilot's nor a tribe's.
    if (!['mine', 'tribe'].includes(host)) expect(html).toContain('fleet-spotlight')
    expect(count(GATES_PATH)).toBe(1)
    expect(count(FLEETS_PATH)).toBe(1)
})

test.each(SCHEDULE_PARTIALS.map(([name, component, url]) => [name, component, url] as [string, any, string]))(
    '%s: a denied pilot gets 403 promptly while the fleets request never answers', async (_name, component, url) => {
        hanging.add(FLEETS_PATH)
        const outcome = await Promise.race([
            render(component, `${url}?host=mine`, DENIED).then((rendered) => rendered.response.status),
            new Promise<string>((resolve) => setTimeout(() => resolve('timed out'), 1500)),
        ])

        expect(outcome).toBe(403)
    })

test('the form-up select answers a denied pilot with 403 promptly while the locations never answer', async () => {
    hanging.add(LOCATIONS_PATH)
    const outcome = await Promise.race([
        render(FormUpSelectPartial, FORM_UP_URL, DENIED).then((rendered) => rendered.response.status),
        new Promise<string>((resolve) => setTimeout(() => resolve('timed out'), 1500)),
    ])

    expect(outcome).toBe(403)
})

const ODD_SLUGS = ['', '..', '../users/me', 'a/b', 'a%2Fb', '%2e%2e', 'FRONTLINE', 'front line', 'frontline%00']

test.each(ODD_SLUGS)('campaign orders with slug "%s" never request outside /api/campaigns/<key>', async (slug) => {
    const { response } = await render(CampaignOrdersPartial, `${PARTIALS}/campaign_orders_component?slug=${slug}`, DENIED)

    expect(response.status).toBeLessThan(500)
    for (const path of requested) {
        if (path === GATES_PATH) continue
        expect(path).toMatch(/^\/api\/campaigns\/[^/.]+(\/week)?$/i)
    }
    expect(requested.filter((path) => path.includes('..'))).toEqual([])
})

test('campaign orders without a slug parameter do not crash and request nothing but the gates', async () => {
    const { response } = await render(CampaignOrdersPartial, `${PARTIALS}/campaign_orders_component`, DENIED)

    expect(response.status).toBeLessThan(500)
    expect(requested.filter((path) => path !== GATES_PATH)).toEqual([])
})

test('campaign orders for an allowed pilot: the campaign request failing shows ErrorRefetch, not a crash', async () => {
    failing.add(CAMPAIGN_PATH)
    const { response, html } = await render(CampaignOrdersPartial, ORDERS_URL)

    expect(response.status).toBe(200)
    expect(html).toContain(`${CAMPAIGN_PATH} is down`)
    expect(count(CAMPAIGN_PATH)).toBe(1)
})

test('campaign orders do not leave an unhandled rejection when the pilot is denied and both campaign requests fail', async () => {
    failing.add(CAMPAIGN_PATH)
    failing.add(WEEK_PATH)
    const { result, rejections } = await without_unhandled_rejections(() => render(CampaignOrdersPartial, ORDERS_URL, DENIED))

    expect(result.response.status).toBe(403)
    expect(rejections).toEqual([])
})

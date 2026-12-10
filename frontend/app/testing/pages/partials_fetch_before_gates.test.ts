// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
//
// The polled partials start their data fetch while the gates load, instead
// of after them (#3529). The gate still decides what is rendered: a denied
// pilot gets the same 403 and the data is discarded.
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

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

beforeEach(() => {
    requested = []
    failing = new Set()
    campaign = { viewer_ally: false }
    hold_gates = false
    gates_answered = false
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
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        }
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
const duplicates = () => requested.filter((path, index) => requested.indexOf(path) !== index)

test('the schedule refresh requests the fleets before the gates have answered', async () => {
    const { response, html } = await render_while_gates_load(RefreshPartial, REFRESH_URL, FLEETS_PATH)

    expect(response.status).toBe(200)
    expect(html).toContain('fleet-spotlight')
})

test('the schedule refresh makes each API call once', async () => {
    const { response } = await render(RefreshPartial, REFRESH_URL)

    expect(response.status).toBe(200)
    expect(count(GATES_PATH)).toBe(1)
    expect(count(FLEETS_PATH)).toBe(1)
    expect(duplicates()).toEqual([])
})

test('the schedule refresh still refuses a pilot without fleets.view, and renders none of the schedule', async () => {
    const { response, html } = await render(RefreshPartial, REFRESH_URL, DENIED)

    expect(response.status).toBe(403)
    expect(html).toBe('')
    // The allowed difference: the schedule (and its two metrics calls) was already requested, once.
    expect(count(FLEETS_PATH)).toBe(1)
})

test('the schedule refresh still refuses a denied pilot when the fleets request fails too', async () => {
    failing.add(FLEETS_PATH)
    const rejections: unknown[] = []
    const on_rejection = (reason: unknown) => rejections.push(reason)
    process.on('unhandledRejection', on_rejection)

    try {
        const { response } = await render(RefreshPartial, REFRESH_URL, DENIED)
        // Unhandled rejections are reported after the microtask queue drains.
        await new Promise((resolve) => setTimeout(resolve, 20))

        expect(response.status).toBe(403)
        expect(rejections).toEqual([])
    } finally {
        process.off('unhandledRejection', on_rejection)
    }
})

test('the schedule refresh still answers 500 when the fleets request fails, so htmx keeps the schedule on screen', async () => {
    failing.add(FLEETS_PATH)
    const { response } = await render(RefreshPartial, REFRESH_URL)

    expect(response.status).toBe(500)
})

test('the schedule refresh refuses a signed-out visitor without calling the API', async () => {
    const { response } = await render(RefreshPartial, REFRESH_URL, '')

    expect(response.status).toBe(403)
    expect(requested).toEqual([])
})

test('the first schedule load requests the fleets before the gates have answered', async () => {
    const { response, html } = await render_while_gates_load(InitialPartial, INITIAL_URL, FLEETS_PATH)

    expect(response.status).toBe(200)
    expect(html).toContain('fleet-spotlight')
    expect(duplicates()).toEqual([])
})

test('the first schedule load still refuses a denied pilot and still shows ErrorRefetch on failure', async () => {
    const denied = await render(InitialPartial, INITIAL_URL, DENIED)
    expect(denied.response.status).toBe(403)
    expect(denied.html).toBe('')

    failing.add(FLEETS_PATH)
    const failed = await render(InitialPartial, INITIAL_URL)
    expect(failed.response.status).toBe(200)
    expect(failed.html).toContain(`${FLEETS_PATH} is down`)
    expect(failed.html).not.toContain('fleet-spotlight')
})

test('the form-up select requests the locations before the gates have answered', async () => {
    const { response } = await render_while_gates_load(FormUpSelectPartial, FORM_UP_URL, LOCATIONS_PATH)

    expect(response.status).toBe(200)
    expect(count(LOCATIONS_PATH)).toBe(1)
    expect(duplicates()).toEqual([])
})

test('the form-up select still refuses a pilot without fleets.create, and still renders without locations', async () => {
    const denied = await render(FormUpSelectPartial, FORM_UP_URL, DENIED)
    expect(denied.response.status).toBe(403)

    failing.add(LOCATIONS_PATH)
    const failed = await render(FormUpSelectPartial, FORM_UP_URL)
    expect(failed.response.status).toBe(200)
    expect(failed.html).not.toContain('<select')
})

test('the character error count requests the characters before the gates have answered', async () => {
    const { response, html } = await render_while_gates_load(CharacterErrorsPartial, CHARACTER_ERRORS_URL, CHARACTERS_PATH)

    expect(response.status).toBe(200)
    // No main character is one error.
    expect(html).toContain('set_character_errors_count(1)')
    expect(duplicates()).toEqual([])
})

test('the character error count still renders a zero count when the characters request fails or nobody is signed in', async () => {
    failing.add(CHARACTERS_PATH)
    const failed = await render(CharacterErrorsPartial, CHARACTER_ERRORS_URL)
    expect(failed.response.status).toBe(200)
    expect(failed.html).toContain('set_character_errors_count(0)')

    requested = []
    const signed_out = await render(CharacterErrorsPartial, CHARACTER_ERRORS_URL, '')
    expect(signed_out.html).toContain('set_character_errors_count(0)')
    expect(requested).toEqual([])
})

test('campaign orders request the campaign and its week before the gates have answered', async () => {
    // The week fails so the partial renders ErrorRefetch: the table itself is covered by its own tests.
    failing.add(WEEK_PATH)
    const { response, html } = await render_while_gates_load(CampaignOrdersPartial, ORDERS_URL, WEEK_PATH)

    expect(response.status).toBe(200)
    expect(html).toContain(`${WEEK_PATH} is down`)
    expect(count(CAMPAIGN_PATH)).toBe(1)
    expect(count(WEEK_PATH)).toBe(1)
})

test('campaign orders still refuse a pilot who has neither the gate nor an ally seat', async () => {
    const { response, html } = await render(CampaignOrdersPartial, ORDERS_URL, DENIED)

    expect(response.status).toBe(403)
    expect(html).toBe('')
})

test('campaign orders refuse a pilot without the gate when the campaign request fails', async () => {
    failing.add(CAMPAIGN_PATH)
    const { response } = await render(CampaignOrdersPartial, ORDERS_URL, DENIED)

    expect(response.status).toBe(403)
})

test('campaign orders let an ally in from the campaign already requested, without fetching it twice', async () => {
    campaign = { viewer_ally: true }
    failing.add(WEEK_PATH)
    const { response, html } = await render(CampaignOrdersPartial, ORDERS_URL, DENIED)

    expect(response.status).toBe(200)
    expect(html).toContain(`${WEEK_PATH} is down`)
    expect(count(CAMPAIGN_PATH)).toBe(1)
    expect(count(WEEK_PATH)).toBe(1)
})

test('campaign orders request nothing early for a slug that is not a campaign key', async () => {
    hold_gates = true
    const rendering = render(CampaignOrdersPartial, `${PARTIALS}/campaign_orders_component?slug=..%2Fusers%2Fme`, DENIED)
    await vi.waitFor(() => expect(requested).toContain(GATES_PATH), { timeout: 2000 })
    // Give an early request the chance to start before the gates answer.
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(requested).toEqual([GATES_PATH])
    release_gates()

    const { response } = await rendering
    expect(response.status).toBe(403)
    expect(requested).toEqual([GATES_PATH])
})

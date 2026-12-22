// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import { Window } from 'happy-dom'

const api = vi.hoisted(() => ({
    doctrine: vi.fn(), plans: vi.fn(), submit: vi.fn(), update: vi.fn(), admin: { value: false },
}))
vi.mock('@helpers/api.minmatar.org/doctrines', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/doctrines')>()),
    get_doctrine_by_id: api.doctrine,
}))
vi.mock('@helpers/api.minmatar.org/skill_plans', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/skill_plans')>()),
    get_my_doctrine_skill_plans: api.plans,
}))
vi.mock('@helpers/api.minmatar.org/locations', () => ({ get_locations_by_ids: async () => [] }))
vi.mock('@helpers/api.minmatar.org/ships', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/ships')>()),
    get_fittings: async () => [FIT, LOGI, ACADEMY, DREAD, NAVY_DREAD],
}))
vi.mock('@helpers/api.minmatar.org/doctrine_changes', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/doctrine_changes')>()),
    submit_doctrine_change: api.submit,
    get_change_requests: async () => [],
}))
vi.mock('@helpers/api.minmatar.org/fitting_admin', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/fitting_admin')>()),
    update_doctrine: api.update,
}))
// The SDE snapshot isn't in the checkout.
vi.mock('@helpers/fetching/ships', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/ships')>()),
    get_fitting_item: async (fitting: any) => ({
        id: fitting.id, fitting_name: fitting.name, fitting_type: '', ship_type: 'Cruiser',
        ship_name: fitting.name, ship_id: fitting.ship_id, eft_format: '', tags: [],
    }),
}))
vi.mock('@helpers/sde/ships', async (original) => ({
    ...(await original<typeof import('@helpers/sde/ships')>()),
    get_ships_type: async (ids: number[]) => ids.map((ship_id) => ({ ship_id, type: [DREAD.ship_id, NAVY_DREAD.ship_id].includes(ship_id) ? 'Dreadnought' : 'Cruiser' })),
}))
vi.mock('@helpers/sde/items', async (original) => ({
    ...(await original<typeof import('@helpers/sde/items')>()),
    get_type_names: async () => new Map(),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ led_corporations: [] }),
    can: () => false,
}))
vi.mock('@helpers/doctrine_editor', async (original) => ({
    ...(await original<typeof import('@helpers/doctrine_editor')>()),
    can_admin_fittings: () => api.admin.value,
    can_edit_doctrines: async () => true,
}))

import DetailsPartial from '@/pages/partials/doctrine_details_component.astro'
import ChangeForm from '@/pages/partials/doctrine_change_form_component.astro'
import DoctrinePage from '@/pages/ships/doctrines/[doctrine_id].astro'
import EditPage from '@/pages/ships/doctrines/edit/[doctrine_id].astro'

const FIT = { id: 11, name: 'Rifter', ship_id: 587, doctrine_role: 'damage', doctrine_role_set: false }
const LOGI = { id: 12, name: 'Scythe', ship_id: 631, doctrine_role: 'fleet-support', doctrine_role_set: true }
const DREAD = { id: 13, name: '[FL33T] Revelation', ship_id: 19720, doctrine_role: null, doctrine_role_set: false, capital_class: 'dread', capital_order: 'primary' }
const NAVY_DREAD = { ...DREAD, id: 14, name: '[FL33T] Revelation Navy Issue', ship_id: 73790, capital_order: null }
const ACADEMY = { id: 15, name: '[FL33T] Exequror', ship_id: 634, doctrine_role: 'remote-repair', doctrine_role_set: false }
const DOCTRINE = {
    id: 5, name: 'Rifters', type: 'non_strategic', description: 'Go fast.', created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
    primary_fittings: [FIT], secondary_fittings: [ACADEMY], support_fittings: [LOGI], utility_fittings: [], alts_fittings: [], capitals_fittings: [NAVY_DREAD, DREAD],
    sig_ids: [], location_ids: [], retired: false,
}
const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'rdy' }).encode()

async function render(partial: any, path: string, { form, signed_in = true }: { form?: Record<string, string | string[]>, signed_in?: boolean } = {}) {
    const container = await AstroContainer.create()
    const headers = { ...(signed_in ? { cookie: `auth_token=${AUTH_TOKEN}` } : {}), 'hx-request': 'true' }
    const init = form
        ? { method: 'POST', body: new URLSearchParams(Object.entries(form).flatMap(([key, value]) => [value].flat().map((one) => [key, one]))), headers: { ...headers, 'content-type': 'application/x-www-form-urlencoded' } }
        : { headers }
    const response = await container.renderToResponse(partial, { request: new Request(`http://localhost:4321/partials/${path}`, init) })
    return { status: response.status, html: await response.text() }
}

beforeEach(() => {
    api.admin.value = false
    api.doctrine.mockReset().mockResolvedValue(DOCTRINE)
    api.plans.mockReset().mockResolvedValue({
        academy: false, doctrine_id: 5, name: 'Rifters', plans: [],
        fittings: [{ fitting_id: 11, name: 'Rifter', ship_id: 587, srp_amount: 5_000_000, characters: [{ character_id: 1, name: 'Hek Roamer', rated: true, ready: false, unlocked: true, missing: [] }] }],
    })
    api.submit.mockReset().mockResolvedValue({})
    api.update.mockReset().mockResolvedValue({})
})

describe('the doctrine page body', () => {
    const PATH = 'doctrine_details_component/?doctrine_id=5'

    test('ships are under their role with whether the viewer can fly them and SRP', async () => {
        const { html } = await render(DetailsPartial, PATH)
        expect(html).toMatch(/Damage<\/h2>/)
        expect(html).toMatch(/Fleet Support<\/h2>/)
        expect(html).toContain('/guides/damage-guide')
        expect(html.match(/Skills short/g)).toHaveLength(1)
        expect(html.match(/Covered by SRP/g)).toHaveLength(1)
        // A member leaves the Academy's ship to its pilots.
        expect(html.match(/For Academy pilots/g)).toHaveLength(1)
        // The dread to bring first is before the other one.
        expect(html.indexOf('>[FL33T] Revelation<')).toBeLessThan(html.indexOf('>[FL33T] Revelation Navy Issue<'))
    })

    test('an academy pilot gets the same page with their own ship in green', async () => {
        const plans = await api.plans()
        api.plans.mockResolvedValue({ ...plans, academy: true, fittings: [{ ...plans.fittings[0], characters: [{ ...plans.fittings[0].characters[0], unlocked: false }] }] })
        const { html } = await render(DetailsPartial, PATH)
        expect(html).toMatch(/Damage<\/h2>/)
        expect(html).not.toContain('For Academy pilots')
        expect(html.match(/doctrine-ship--academy[" ]/g)).toHaveLength(1)
        expect(html.match(/Can’t fly yet/g)).toHaveLength(1)
    })

    test('when the skill check fails the ships still show', async () => {
        api.plans.mockRejectedValue(new Error('ESI is down'))
        const { status, html } = await render(DetailsPartial, PATH)
        expect(status).toBe(200)
        expect(html).toMatch(/Damage<\/h2>/)
        expect(html).not.toContain('Skills short')
    })

    test("signed out, nobody's skills are asked for", async () => {
        const { html } = await render(DetailsPartial, PATH, { signed_in: false })
        expect(api.plans).not.toHaveBeenCalled()
        expect(html).toMatch(/Damage<\/h2>/)
    })
})

describe('the doctrine page', () => {
    test('it ends with the ships: no recent fleets and no list of characters', async () => {
        const container = await AstroContainer.create()
        const response = await container.renderToResponse(DoctrinePage, {
            params: { doctrine_id: '5-rifters' },
            request: new Request('http://localhost:4321/ships/doctrines/5-rifters/', { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
        })
        expect(response.status).toBe(200)
        const html = await response.text()
        expect(html).toMatch(/Fleet Support<\/h2>/)
        // Each card still says whether the viewer can fly it.
        expect(html.match(/Skills short/g)).toHaveLength(1)
        expect(html).not.toContain('Recent fleets')
        expect(html).not.toContain('skill_readiness_component')
    })
})

describe("the doctrine editor's headings", () => {
    const FORM = { name: 'Rifters', type: 'non_strategic', description: 'Go fast.', primary: '11', support: '12', page_roles: 'true' }
    const path = (intent: string) => `doctrine_change_form_component/?doctrine_id=5&intent=${intent}`

    test('a chosen heading is listed in the review and an unchanged one is not', async () => {
        const { html } = await render(ChangeForm, path('review'), { form: { ...FORM, page_role_11: 'fleet-disruption', page_role_12: 'fleet-support' } })
        expect(html).toContain('Shown under Fleet Disruption')
        expect(html).not.toContain('Shown under Fleet Support')
        expect(html).not.toContain('Heading set by its modules')
    })

    test('clearing a chosen heading hands it back to the modules', async () => {
        const { html } = await render(ChangeForm, path('review'), { form: { ...FORM, page_role_12: '' } })
        expect(html).toContain('Heading set by its modules')
        await render(ChangeForm, path('submit'), { form: { ...FORM, page_role_12: '' } })
        expect(api.submit).toHaveBeenLastCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ fleet_roles: {}, preview: false }))
    })

    test('an unknown heading is dropped, and an older page leaves the headings alone', async () => {
        await render(ChangeForm, path('submit'), { form: { ...FORM, page_role_11: 'captain', page_role_12: 'remote-repair' } })
        expect(api.submit.mock.calls[0][2].fleet_roles).toEqual({ 12: 'remote-repair' })
        const { page_roles: _, ...older } = FORM
        await render(ChangeForm, path('submit'), { form: older })
        expect(api.submit.mock.calls[1][2]).not.toHaveProperty('fleet_roles')
    })

    test("a fitting admin's direct save carries the headings", async () => {
        api.admin.value = true
        await render(ChangeForm, path('apply_now'), { form: { ...FORM, page_role_11: 'tackle', page_role_12: 'remote-repair' } })
        expect(api.update).toHaveBeenCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ fleet_roles: { 12: 'remote-repair' } }))
    })
})

describe("the doctrine editor's capital order", () => {
    const FORM = {
        name: 'Rifters', type: 'non_strategic', description: 'Go fast.', primary: '11', secondary: '15', support: '12', capitals: ['13', '14'],
        page_roles: 'true', page_role_12: 'fleet-support',
    }
    const path = (intent: string) => `doctrine_change_form_component/?doctrine_id=5&intent=${intent}`

    test('a swap is listed in the review and sent', async () => {
        const form = { ...FORM, capital_order_13: 'secondary', capital_order_14: 'primary' }
        const { html } = await render(ChangeForm, path('review'), { form })
        expect(html).toContain('Now Primary')
        expect(html).toContain('Now Secondary')
        await render(ChangeForm, path('submit'), { form })
        expect(api.submit).toHaveBeenLastCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ capital_order: { 13: 'secondary', 14: 'primary' } }))
    })

    test("an unchanged order isn't a change, no order clears it, and nonsense is dropped", async () => {
        const kept = await render(ChangeForm, path('review'), { form: { ...FORM, capital_order_13: 'primary', capital_order_14: '' } })
        expect(kept.html).not.toMatch(/Now (Primary|Secondary)|No order now/)
        const cleared = await render(ChangeForm, path('review'), { form: { ...FORM, capital_order_13: '', capital_order_14: 'last' } })
        expect(cleared.html.match(/No order now/g)).toHaveLength(1)
        expect(api.submit.mock.lastCall?.[2].capital_order).toEqual({})
    })

    test('a direct save carries the order, and an older page leaves it alone', async () => {
        api.admin.value = true
        await render(ChangeForm, path('apply_now'), { form: { ...FORM, capital_order_14: 'primary' } })
        expect(api.update).toHaveBeenCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ capital_order: { 14: 'primary' } }))
        const { page_roles: _, ...older } = FORM
        await render(ChangeForm, path('submit'), { form: older })
        expect(api.submit.mock.lastCall?.[2]).not.toHaveProperty('capital_order')
    })
})

describe('the doctrine editor page', () => {
    async function editor() {
        const container = await AstroContainer.create()
        const response = await container.renderToResponse(EditPage, {
            params: { doctrine_id: '5' },
            request: new Request('http://localhost:4321/ships/doctrines/edit/5/', { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
        })
        const { document } = new Window()
        document.body.innerHTML = await response.text()
        const form = document.querySelector('#doctrine-form')!
        // The form's own Alpine state, without a browser.
        return { form, state: new Function(`return (${form.getAttribute('x-data')})`)() }
    }

    test("the capitals have a list per class, and the core list isn't called Primary", async () => {
        const { form } = await editor()
        const titles = [...form.querySelectorAll('h3')].map((title) => title.textContent?.trim().replace(/\s+/g, ' '))
        expect(titles).toEqual(['Core 1', 'Academy 1 L3ARN pilots only', 'Support 1', 'Utility 0', 'Dreads 2', 'Carriers 0', 'FAX 0', 'Capitals 0', 'Alts 0'])
    })

    test('making a dread Primary moves the old one to Secondary, and both count as changes', async () => {
        const { state } = await editor()
        expect(state.change_count()).toBe(0)
        state.set_order(14, 'primary')
        expect(state.orders).toEqual({ 13: 'secondary', 14: 'primary' })
        expect(state.change_count()).toBe(2)
        state.discard()
        expect(state.change_count()).toBe(0)
        // Out of the capitals, its order goes with it: one change, not two.
        state.set_order(13, '')
        state.set_role('capitals', 13, 'alts')
        expect(state.change_count()).toBe(1)
        expect(state.section_count('capitals', 'dread')).toBe(1)
        expect(state.is_empty('capitals', 'carrier')).toBe(true)
    })
})

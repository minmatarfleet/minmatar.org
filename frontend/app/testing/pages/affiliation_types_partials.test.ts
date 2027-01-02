// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({ type: vi.fn(), search: vi.fn(), impact: vi.fn(), set: vi.fn(), allowed: { value: true } }))
vi.mock('@helpers/api.minmatar.org/affiliation_types', () => ({
    get_affiliation_type: api.type,
    search_affiliation_corporations: api.search,
    get_affiliation_impact: api.impact,
}))
vi.mock('@helpers/api.minmatar.org/corporations', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/corporations')>()),
    set_corporation_affiliation: api.set,
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
    can: () => api.allowed.value,
}))

import TypePartial from '@/pages/partials/affiliation_type_component.astro'
import SearchPartial from '@/pages/partials/affiliation_search_component.astro'
import ImpactPartial from '@/pages/partials/affiliation_impact_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'people' }).encode()
const DATA = {
    affiliation_id: 3,
    name: 'Alliance',
    default: false,
    requires_trial: true,
    corporations: [],
    alliance_count: 0,
    faction_count: 0,
    pilot_count: 0,
    history: [],
}

async function render(partial: any, name: string, query: string, init: { method?: string, htmx?: boolean } = {}) {
    const container = await AstroContainer.create()
    const headers: Record<string, string> = { cookie: `auth_token=${AUTH_TOKEN}` }
    if (init.htmx ?? true) headers['hx-request'] = 'true'
    const url = `http://localhost:4321/partials/${name}/?${query}`
    const response = await container.renderToResponse(partial, { request: new Request(url, { method: init.method ?? 'GET', headers }) })
    const toast = JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null
    return { status: response.status, html: await response.text(), toast }
}
const change = 'affiliation_id=3&corporation_id=98000001&action=add'

beforeEach(() => {
    api.allowed.value = true
    api.type.mockReset().mockResolvedValue(DATA)
    api.search.mockReset()
    api.impact.mockReset()
    api.set.mockReset().mockResolvedValue({})
})

describe('affiliation types partials', () => {
    test('all three refuse a pilot without the gate', async () => {
        api.allowed.value = false
        expect((await render(TypePartial, 'affiliation_type_component', change, { method: 'POST' })).status).toBe(403)
        expect((await render(SearchPartial, 'affiliation_search_component', 'affiliation_id=3&q=corp')).status).toBe(403)
        expect((await render(ImpactPartial, 'affiliation_impact_component', change)).status).toBe(403)
        expect(api.set).not.toHaveBeenCalled()
    })

    test('a confirmed change is saved and the section comes back', async () => {
        const { html } = await render(TypePartial, 'affiliation_type_component', change, { method: 'POST' })
        expect(api.set).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, 3, true)
        expect(html).toContain('id="affiliation-type-3"')
    })

    test('a toast names the corporation that was added or taken off', async () => {
        api.type.mockResolvedValue({ ...DATA, corporations: [{ corporation_id: 98000001, name: 'Ember Forge', ticker: 'EMBR', registered_pilots: 3 }] })
        expect((await render(TypePartial, 'affiliation_type_component', change, { method: 'POST' })).toast).toEqual({ text: 'Ember Forge added' })

        api.type.mockResolvedValue({ ...DATA, history: [{ action: 'removed', corporation_name: 'Ember Forge', changed_by: null, changed_at: '2027-01-01T00:00:00Z' }] })
        expect((await render(TypePartial, 'affiliation_type_component', change.replace('add', 'remove'), { method: 'POST' })).toast).toEqual({ text: 'Ember Forge removed' })
        expect((await render(TypePartial, 'affiliation_type_component', 'affiliation_id=3')).toast).toBeNull()
    })

    test('a plain form post changes nothing', async () => {
        const { status } = await render(TypePartial, 'affiliation_type_component', change, { method: 'POST', htmx: false })
        expect(status).toBe(403)
        expect(api.set).not.toHaveBeenCalled()
    })

    test('a save the API errors on is a red toast over the current state', async () => {
        api.set.mockImplementation(async () => { throw new Error('Error 502') })
        const { html, toast } = await render(TypePartial, 'affiliation_type_component', change, { method: 'POST' })
        expect(html).toContain('id="affiliation-type-3"')
        expect(toast).toMatchObject({ text: 'Nothing was changed', tone: 'failed' })
    })

    test('one letter searches for nothing', async () => {
        await render(SearchPartial, 'affiliation_search_component', 'affiliation_id=3&q=a')
        expect(api.search).not.toHaveBeenCalled()
    })

    test('a failed search offers to try again', async () => {
        api.search.mockImplementation(async () => { throw new Error('Error 502') })
        const { html } = await render(SearchPartial, 'affiliation_search_component', 'affiliation_id=3&q=found')
        expect(html).toContain('affiliation_search_component')
        expect(html).toContain('hx-get')
    })

    test('search results offer to add the corporation', async () => {
        api.search.mockResolvedValue([{ corporation_id: 98000009, name: 'Found Corp', ticker: 'FND' }])
        const { html } = await render(SearchPartial, 'affiliation_search_component', 'affiliation_id=3&q=found')
        expect(html).toContain('Add Found Corp to Alliance?')
        expect(html).toContain('affiliation_impact_component')
    })

    test('no confirm button when the pilots could not be counted', async () => {
        api.impact.mockImplementation(async () => { throw new Error('Error 502') })
        const { html } = await render(ImpactPartial, 'affiliation_impact_component', change)
        expect(html).toContain('affiliation_impact_component')
        expect(html).not.toContain('hx-post')
    })

    test('the counted dialog carries the button that makes the change', async () => {
        api.impact.mockResolvedValue({ pilots: 2, moves: [{ from_type: null, to_type: 'Alliance', count: 2 }], keeps: [], trials_starting: 2, trials_ending: 0, leave_ending: 0 })
        const { html } = await render(ImpactPartial, 'affiliation_impact_component', change)
        expect(api.impact).toHaveBeenCalledWith(AUTH_TOKEN, 3, 98000001, 'add')
        expect(html).toContain('hx-post')
        expect(html).toContain('#affiliation-type-3')
    })
})

// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({
    retired: vi.fn(), restore: vi.fn(), retire: vi.fn(), history: vi.fn(), propose_retire: vi.fn(),
    admin: { value: true }, proposer: { value: true },
}))
vi.mock('@helpers/api.minmatar.org/fitting_admin', () => ({
    get_retired: api.retired,
    restore_item: api.restore,
    retire_item: api.retire,
    get_history: api.history,
    propose_retire: api.propose_retire,
    get_admin_fitting: vi.fn(),
    restore_version: vi.fn(),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
}))
vi.mock('@helpers/doctrine_editor', async (original) => ({
    ...(await original<typeof import('@helpers/doctrine_editor')>()),
    can_admin_fittings: () => api.admin.value,
    can_edit_doctrines: async () => api.proposer.value,
}))

import RetiredPartial from '@/pages/partials/retired_items_component.astro'
import FittingTools from '@/pages/partials/fitting_tools_component.astro'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'rdy' }).encode()

async function render(partial: any, name: string, query: string, method = 'GET') {
    const container = await AstroContainer.create()
    const headers = { cookie: `auth_token=${AUTH_TOKEN}`, 'hx-request': 'true' }
    const post = method === 'POST'
    ? { body: new URLSearchParams(), headers: { ...headers, 'content-type': 'application/x-www-form-urlencoded' } }
    : { headers }
    const request = new Request(`http://localhost:4321/partials/${name}/?${query}`, { method, ...post })
    const response = await container.renderToResponse(partial, { request })
    return { status: response.status, html: await response.text() }
}

beforeEach(() => {
    api.admin.value = true
    api.proposer.value = true
    api.retired.mockReset().mockResolvedValue([])
    api.restore.mockReset().mockResolvedValue({})
    api.retire.mockReset().mockResolvedValue({})
    api.history.mockReset().mockResolvedValue([])
    api.propose_retire.mockReset().mockResolvedValue({})
})

describe('fitting admin partials', () => {
    test('the retired list is for fitting admins only', async () => {
        api.admin.value = false
        expect((await render(RetiredPartial, 'retired_items_component', '')).status).toBe(403)
        expect(api.retired).not.toHaveBeenCalled()
    })

    test('a restore calls the API for the chosen kind and id', async () => {
        api.retired.mockResolvedValue([{ id: 7, name: 'Old fit', retired_at: null }])
        await render(RetiredPartial, 'retired_items_component', 'kind=doctrines&id=7', 'POST')
        expect(api.restore).toHaveBeenCalledWith(AUTH_TOKEN, 'doctrines', 7)
    })

    test('fitting tools refuse a pilot who can neither propose nor administer', async () => {
        api.admin.value = false
        api.proposer.value = false
        expect((await render(FittingTools, 'fitting_tools_component', 'fitting_id=3')).status).toBe(403)
    })

    test('a proposer cannot retire a fitting directly', async () => {
        api.admin.value = false
        await render(FittingTools, 'fitting_tools_component', 'fitting_id=3&intent=retire', 'POST')
        expect(api.retire).not.toHaveBeenCalled()
    })

    test('a proposer files a retirement proposal', async () => {
        api.admin.value = false
        await render(FittingTools, 'fitting_tools_component', 'fitting_id=3&intent=propose_retire', 'POST')
        expect(api.propose_retire).toHaveBeenCalledWith(AUTH_TOKEN, 'fittings', 3, '')
    })

    test('history shows who, how, why and what, and restores only a version that differs', async () => {
        api.admin.value = false
        const diffs = [{ field: 'eft_format', label: 'EFT', lines: [{ kind: 'add', text: 'Stasis Webifier II' }] }]
        const version = { version_id: 'abc', name: 'AC Rifter', created_at: '2026-12-21T22:05:00Z', actor: '', proposed_by: '', note: '', changes: [], diffs: [] }
        api.history.mockResolvedValue([
            { ...version, id: 12, number: 3, source: 'request', actor: 'Rena', proposed_by: 'Hek Roamer', note: 'More $& tackle', changes: diffs },
            { ...version, id: 11, number: 2, source: 'outside', diffs },
        ])
        const { html } = await render(FittingTools, 'fitting_tools_component', 'fitting_id=3')
        expect(html).toContain('Mon 21 Dec, 22:05 EVE')
        expect(html).toContain('Rena')
        expect(html).toContain('Approved change request · Proposed by Hek Roamer')
        expect(html).toMatch(/More \$&\S* tackle/)
        expect(html).toContain('+ Stasis Webifier II')
        expect(html).toContain('Changed outside the site')
        expect(html.match(/name="history_id"/g)).toHaveLength(1)
        expect(html).toContain('name="history_id" value="11"')
        expect(html).toContain('before=2')
        expect(html).not.toContain('Newest changes')
    })

    test('an older page of the history asks the API for it and links back', async () => {
        api.admin.value = false
        const { html } = await render(FittingTools, 'fitting_tools_component', 'fitting_id=3&before=51')
        expect(api.history).toHaveBeenCalledWith(AUTH_TOKEN, 'fittings', 3, 51)
        expect(html).toContain('Newest changes')
    })
})

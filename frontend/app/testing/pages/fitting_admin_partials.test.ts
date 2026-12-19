// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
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
})

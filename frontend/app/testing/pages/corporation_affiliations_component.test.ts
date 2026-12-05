// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({ get: vi.fn(), set: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/corporations', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/corporations')>()),
    get_corporation_affiliations: api.get,
    set_corporation_affiliation: api.set,
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
    can: () => true,
}))

import Affiliations from '@/pages/partials/corporation_affiliations_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'people' }).encode()
const URL_ = 'http://localhost:4321/partials/corporation_affiliations_component/?corporation_id=98000001&action=add&affiliation_id=3'
const DATA = {
    name: 'Empire Express',
    effective_affiliation: 'Alliance',
    affiliations: [],
    generate_corporation_groups: false,
    corporation_groups: [],
    history: [],
}

beforeEach(() => {
    api.get.mockReset().mockResolvedValue(DATA)
    api.set.mockReset()
})

test("a save the API errors on says Couldn't save over the current state", async () => {
    api.set.mockImplementation(async () => { throw new Error('Error 502') })
    const container = await AstroContainer.create()
    const headers = { cookie: `auth_token=${AUTH_TOKEN}`, 'hx-request': 'true' }
    const response = await container.renderToResponse(Affiliations, { request: new Request(URL_, { method: 'POST', headers }) })
    const html = await response.text()

    expect(api.set).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, 3, true)
    expect(html).toContain('id="corporation-affiliations"')
    expect(html).toContain('t save the change. Try again.')
})

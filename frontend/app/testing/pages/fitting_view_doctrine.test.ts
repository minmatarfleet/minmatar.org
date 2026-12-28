// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({ readiness: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/ships', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/ships')>()),
    get_fitting_by_id: async () => ({ id: 21, name: '[FL33T] Guardian', ship_id: 11987, eft_format: '[Guardian, [FL33T] Guardian]' }),
    get_fitting_skill_plan: async () => null,
    get_fitting_check: async () => { throw new Error('timed out') },
    get_fitting_supply: async () => [],
    get_fitting_pilots: async () => [],
}))
vi.mock('@helpers/api.minmatar.org/skill_plans', () => ({ get_my_fitting_skill_plan: async () => null }))
vi.mock('@helpers/api.minmatar.org/doctrines', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/doctrines')>()),
    get_doctrine_readiness: api.readiness,
}))
vi.mock('@helpers/fitting_contents', () => ({ fitting_contents: async () => ({ ship_name: 'Guardian', slots: [], drones: [], groups: [] }) }))
vi.mock('@helpers/sde/ships', async (original) => ({
    ...(await original<typeof import('@helpers/sde/ships')>()),
    get_ship_info: async () => ({ name: 'Guardian', is_structure: false }),
}))

import FittingViewPartial from '@/pages/partials/fitting_view_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'rdy' }).encode()
const AWAY = {
    doctrine_id: 4, academy: false, ready: false, ready_fitting_ids: [], gap: null,
    away: [{ fitting_id: 21, from_name: 'Huola' }], to_name: 'Amamake', to_location_id: 1022,
}

async function open(query: string, signed_in = true) {
    const container = await AstroContainer.create()
    return container.renderToString(FittingViewPartial, {
        request: new Request(`http://localhost:4321/partials/fitting_view_component/?${query}`, {
            headers: { 'hx-request': 'true', ...(signed_in ? { cookie: `auth_token=${AUTH_TOKEN}` } : {}) },
        }),
    })
}

beforeEach(() => {
    api.readiness.mockReset().mockResolvedValue(AWAY)
})

describe('a fit opened from a doctrine', () => {
    test("says the pilot's ship isn't where the doctrine is flown, and how to send it", async () => {
        const html = await open('fitting_id=21&doctrine_id=4')
        expect(html).toContain('Not in Amamake')
        expect(html).toContain('Your Guardian is in Huola.')
        expect(html).toContain('/market/freight/calculator/?to=1022')
    })

    test('a ship in a place the site cannot name is somewhere else', async () => {
        api.readiness.mockResolvedValue({ ...AWAY, away: [{ fitting_id: 21, from_name: null }] })
        expect(await open('fitting_id=21&doctrine_id=4')).toContain('Your Guardian is somewhere else.')
    })

    test.each([
        ['the ship is there', { ...AWAY, away: [] }],
        ['another ship is away', { ...AWAY, away: [{ fitting_id: 22, from_name: 'Huola' }] }],
        ['the viewer may not be told where it is flown', { ...AWAY, to_name: null, to_location_id: null }],
    ])('says nothing when %s', async (_, readiness) => {
        api.readiness.mockResolvedValue(readiness)
        expect(await open('fitting_id=21&doctrine_id=4')).not.toMatch(/Not in|Your Guardian is/)
    })

    test('the fit still opens when the check fails', async () => {
        api.readiness.mockRejectedValue(new Error('timed out'))
        const html = await open('fitting_id=21&doctrine_id=4')
        expect(html).toContain('fitting-copy-bar')
        expect(html).not.toContain('Not in')
    })

    test('is not asked for signed out, or from anywhere else', async () => {
        await open('fitting_id=21&doctrine_id=4', false)
        await open('fitting_id=21')
        expect(api.readiness).not.toHaveBeenCalled()
    })
})
